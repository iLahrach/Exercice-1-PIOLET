"""Quotation, ordering, history and customer guidance use cases."""

import time

from piolet.domain.catalog import PRODUCTS, money
from piolet.domain.commands import Intent
from piolet.domain.quotations import (
    Draft,
    calculate_quote,
    replacement_version,
    revise_draft,
)

from .order_store import OrderStore


def apply_intent(store: OrderStore, intent: Intent) -> str:
    """Apply a resolved intent inside the caller's transaction."""
    match intent.tool:
        case "quote":
            return quote(store, Draft(intent.product, intent.quantity, intent.area))
        case "confirm":
            return confirm(store, intent.number)
        case "cancel":
            return cancel(store)
        case "catalog":
            return catalog(store)
        case "history":
            return history(store, intent.number)
        case _:
            return guide(store, intent.tool)


def catalog(store: OrderStore) -> str:
    lines = ["🧱 *Catalogue PIOLET*"]
    for sku, (name, area, price, _) in PRODUCTS.items():
        lines.append(
            f"*{name}* ({sku})\n{str(area).replace('.', ',')} m² · {money(price)} "
            f"par plaque · Stock : {store.stock(sku)}"
        )
    return "\n\n".join(lines)


def history(store: OrderStore, number: int | None) -> str:
    states = {
        "open": "En attente",
        "sold": "Confirmé",
        "void": "Annulé",
        "replaced": "Remplacé",
        "expired": "Indisponible",
    }
    rows = store.quote_history(number)
    if not rows:
        return "Je ne retrouve aucun devis correspondant dans cette conversation."
    lines = ["📋 *Vos derniers devis*" if not number else "📋 *Détail du devis*"]
    for entry in rows:
        quote = entry.quote
        lines.append(
            f"*Devis {quote.version} · {states[quote.state]}*\n"
            f"{quote.count} × {PRODUCTS[quote.sku][0]} · {money(entry.cents)}"
        )
    return "\n\n".join(lines)


def confirm(store: OrderStore, number: int | None) -> str:
    current = store.current_quote()
    if current is None or not current.can_confirm(number):
        return (
            "Ce devis n’est plus disponible. Écrivez *Mes devis* pour consulter votre historique."
        )
    reserved = store.reserve_stock(current)
    store.set_quote_state(current, "sold" if reserved else "expired")
    if not reserved:
        return "Stock insuffisant. Merci de refaire votre demande."
    store.record_sale(current)
    return (
        f"✅ *Votre commande est confirmée !*\n"
        f"Devis {current.version} · {current.count} × {PRODUCTS[current.sku][0]}"
    )


def cancel(store: OrderStore) -> str:
    draft = store.clear_draft()
    current = store.current_quote()
    if current and current.is_open:
        store.set_quote_state(current, "void")
        return "✅ *Devis annulé.* Aucune plaque réservée."
    return "Demande annulée." if draft else "Aucun devis en attente."


def _format_option(store: OrderStore, sku: str, label: str) -> str:
    _, area, cents, _ = PRODUCTS[sku]
    surface = str(area).replace(".", ",")
    return f"• *{label}* · {surface} m² · {money(cents)} · Stock : {store.stock(sku)}"


def quote(store: OrderStore, change: Draft) -> str:
    current = store.current_quote()
    previous = store.active_draft(time.time())
    request = revise_draft(current, previous, change)
    if request is None:
        return "Indiquez une surface positive ou un nombre entier de plaques."
    if current and current.is_open:
        store.set_quote_state(current, "replaced")
    store.clear_draft()
    product = request.product
    if not request.is_complete:
        store.save_draft(request, request.expires_at(time.time()))
        if request.awaits_format:
            qty, area = request.quantity, request.area
            known = f" pour {qty.replace('.', ',')} {'m²' if area else 'plaques'}" if qty else ""
            return (
                f"💧 *Plaques hydrofuges*\nPrécisez le format{known} :\n\n"
                f"{_format_option(store, 'HYD', 'Grand format')}\n"
                f"{_format_option(store, 'MINI', 'Compact')}"
            )
        if product == "none":
            return (
                "Quel modèle souhaitez-vous ? *Standard*, *hydrofuge grand format* ou *compacte* ?"
            )
        return (
            f"*{PRODUCTS[product][0]}*\nCombien de plaques ou quelle surface en m² souhaitez-vous ?"
        )
    quotation = calculate_quote(request, current)
    count = quotation.quote.count
    available = store.stock(product)
    if count > available:
        store.save_draft(request, request.expires_at(time.time()))
        return f"⚠️ *Stock insuffisant* ({available} plaques disponibles). Quelle quantité souhaitez-vous ?"
    store.save_quote(quotation)
    version = quotation.quote.version
    replaced_version = replacement_version(current, previous)
    replaced = f"Remplace le devis {replaced_version}.\n" if replaced_version is not None else ""
    surface = str(quotation.covered_area).replace(".", ",")
    title = PRODUCTS[product][0]
    return (
        f"📋 *Devis {version}*\n{replaced}\n*{title}* ({product})\n"
        f"• Quantité : {count} × {money(quotation.unit_cents)}\n• Surface couverte : {surface} m²\n\n"
        f"💶 *Total : {money(quotation.total_cents)}*\n\n"
        f"Pour commander, dites ou écrivez :\n*Je valide le devis {version}*\n"
        "Vous pouvez aussi modifier la demande ou répondre *Annuler*."
    )


def guide(store: OrderStore, tool: str) -> str:
    if tool == "delivery":
        return (
            "🚚 *Livraison*\nJe ne peux pas confirmer les zones desservies ni les frais de livraison. "
            "L’équipe commerciale de PIOLET pourra vous renseigner.\n\n"
            "Je peux vérifier le *stock* ou préparer un *devis* pour les plaques."
        )
    if tool == "number":
        return "Pour confirmer, dites *Je valide le devis* suivi de son numéro. Pour annuler, dites *Annuler*."
    if tool == "invalid":
        return (
            "Je peux traiter un modèle à la fois. Pouvez-vous préciser le modèle et la quantité ?"
        )
    if tool == "unknown":
        draft = store.active_draft(time.time())
        if draft and draft.awaits_format:
            return (
                "Je n’ai pas compris votre réponse. Pour vos plaques hydrofuges, "
                "dites *grand format* ou *compact*. Vous pouvez aussi écrire *Annuler*."
            )
    intro = (
        "Bonjour 👋 Bienvenue chez *PIOLET* !"
        if tool == "help"
        else "Je n’ai pas assez d’informations pour répondre à cette question."
    )
    return (
        intro
        + "\nJe peux préparer un devis, afficher le *Catalogue* ou retrouver vos devis avec *Mes devis*."
    )
