"""Conversation tools. The caller owns a single transaction for each turn."""

import sqlite3
import time
from dataclasses import dataclass
from decimal import Decimal
from math import ceil
from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime

from .domain.catalog import PRODUCTS, money
from .intent import Intent


def migrate(db):
    db.execute("""CREATE TABLE IF NOT EXISTS history(
        chat TEXT, version INTEGER, sku TEXT, n INTEGER, cents INTEGER, state TEXT,
        PRIMARY KEY(chat,version))""")
    db.execute("""CREATE TABLE IF NOT EXISTS drafts(
        chat TEXT PRIMARY KEY, product TEXT, qty TEXT, area INTEGER, expires INTEGER)""")
    db.execute("""INSERT OR IGNORE INTO history
        SELECT chat,version,sku,n,cents,'sold' FROM sales""")
    for chat, version, sku, n, state in db.execute("SELECT * FROM quotes"):
        db.execute(
            "INSERT OR IGNORE INTO history VALUES(?,?,?,?,?,?)",
            (chat, version, sku, n, PRODUCTS[sku][2] * n, state),
        )


@dataclass
class Session:
    db: sqlite3.Connection
    chat: str

    def current(self):
        return self.db.execute(
            "SELECT version,sku,n,state FROM quotes WHERE chat=?", (self.chat,)
        ).fetchone() or (0, None, None, None)

    def status(self, state):
        version = self.current()[0]
        self.db.execute("UPDATE quotes SET state=? WHERE chat=?", (state, self.chat))
        self.db.execute(
            "UPDATE history SET state=? WHERE chat=? AND version=?",
            (state, self.chat, version),
        )

    def clear(self):
        return self.db.execute("DELETE FROM drafts WHERE chat=?", (self.chat,)).rowcount

    def stock(self, sku):
        return self.db.execute("SELECT n FROM stock WHERE sku=?", (sku,)).fetchone()[0]


def catalog(session, intent):
    lines = ["🧱 *Catalogue PIOLET*"]
    for sku, (name, area, price, _) in PRODUCTS.items():
        lines.append(
            f"*{name}* ({sku})\n{str(area).replace('.', ',')} m² · {money(price)} "
            f"par plaque · Stock : {session.stock(sku)}"
        )
    return "\n\n".join(lines)


def history(session, intent):
    states = {
        "open": "En attente",
        "sold": "Confirmé",
        "void": "Annulé",
        "replaced": "Remplacé",
        "expired": "Indisponible",
    }
    rows = session.db.execute(
        """SELECT version,sku,n,cents,state FROM history
        WHERE chat=? AND (CAST(? AS INTEGER) IS NULL OR version=?) ORDER BY version DESC LIMIT 10""",
        (session.chat, intent.number, intent.number),
    ).fetchall()
    if not rows:
        return "Je ne retrouve aucun devis correspondant dans cette conversation."
    lines = ["📋 *Vos derniers devis*" if not intent.number else "📋 *Détail du devis*"]
    for v, sku, n, cents, status in rows:
        lines.append(
            f"*Devis {v} · {states[status]}*\n{n} × {PRODUCTS[sku][0]} · {money(cents)}"
        )
    return "\n\n".join(lines)


def confirm(session, intent):
    v, sku, n, state = session.current()
    if state != "open" or v != intent.number:
        return "Ce devis n’est plus disponible. Écrivez *Mes devis* pour consulter votre historique."
    ok = session.db.execute(
        "UPDATE stock SET n=n-? WHERE sku=? AND n>=?", (n, sku, n)
    ).rowcount
    session.status("sold" if ok else "expired")
    if not ok:
        return "Stock insuffisant. Merci de refaire votre demande."
    session.db.execute(
        """INSERT INTO sales SELECT chat,version,sku,n,cents
                          FROM history WHERE chat=? AND version=?""",
        (session.chat, v),
    )
    return f"✅ *Votre commande est confirmée !*\nDevis {v} · {n} × {PRODUCTS[sku][0]}"


def cancel(session, intent):
    draft = session.clear()
    if session.current()[3] == "open":
        session.status("void")
        return "✅ *Devis annulé.* Aucune plaque réservée."
    return "Demande annulée." if draft else "Aucun devis en attente."


def quote(session, intent):
    v, sku, n, status = session.current()
    draft = session.db.execute(
        "SELECT product,qty,area FROM drafts WHERE chat=? AND expires>?",
        (session.chat, time.time()),
    ).fetchone()
    old, qty, area = draft or ("none", None, False)
    product = intent.product
    if product == "none":
        product = old if draft else (sku if status == "open" else "none")
    if intent.quantity is not None:
        qty, area = intent.quantity, intent.area
    if qty is None and not draft and status == "open" and product == sku:
        qty = str(n)
    if qty is not None and (Decimal(qty) <= 0 or (not area and Decimal(qty) % 1)):
        return "Indiquez une surface positive ou un nombre entier de plaques."
    if status == "open":
        session.status("replaced")
    session.clear()
    if product in ("none", "wet") or qty is None:
        session.db.execute(
            "INSERT INTO drafts VALUES(?,?,?,?,?)",
            (session.chat, product, qty, area, int(time.time()) + 1800),
        )
        if product == "wet":
            known = (
                f" pour {qty.replace('.', ',')} {'m²' if area else 'plaques'}"
                if qty
                else ""
            )
            return (
                f"💧 *Plaques hydrofuges*\nPrécisez le format{known} :\n\n"
                f"• *Grand format* · 3 m² · 14,80 € · Stock : {session.stock('HYD')}\n"
                f"• *Compact* · 1,5 m² · 8,90 € · Stock : {session.stock('MINI')}"
            )
        if product == "none":
            return "Quel modèle souhaitez-vous ? *Standard*, *hydrofuge grand format* ou *compacte* ?"
        return f"*{PRODUCTS[product][0]}*\nCombien de plaques ou quelle surface en m² souhaitez-vous ?"
    title, size, price, _ = PRODUCTS[product]
    count = ceil(Decimal(qty) / Decimal(size)) if area else int(qty)
    available = session.stock(product)
    if count > available:
        session.db.execute(
            "INSERT INTO drafts VALUES(?,?,?,?,?)",
            (session.chat, product, qty, area, int(time.time()) + 1800),
        )
        return f"⚠️ *Stock insuffisant* ({available} plaques disponibles). Quelle quantité souhaitez-vous ?"
    version = v + 1
    values = (session.chat, version, product, count)
    session.db.execute(
        "INSERT INTO quotes VALUES(?,?,?,?,'open') ON CONFLICT(chat) DO UPDATE SET version=excluded.version,sku=excluded.sku,n=excluded.n,state=excluded.state",
        values,
    )
    session.db.execute(
        "INSERT INTO history VALUES(?,?,?,?,?,'open')", (*values, count * price)
    )
    replaced = (
        f"Remplace le devis {v}.\n"
        if status == "open" or (draft and status == "replaced")
        else ""
    )
    surface = str(Decimal(size) * count).replace(".", ",")
    return (
        f"📋 *Devis {version}*\n{replaced}\n*{title}* ({product})\n"
        f"• Quantité : {count} × {money(price)}\n• Surface couverte : {surface} m²\n\n"
        f"💶 *Total : {money(count * price)}*\n\n"
        f"Pour commander, dites ou écrivez :\n*Je valide le devis {version}*\n"
        "Vous pouvez aussi modifier la demande ou répondre *Annuler*."
    )


def guide(session, intent):
    if intent.tool == "delivery":
        return (
            "🚚 *Livraison*\nJe ne peux pas confirmer les zones desservies ni les frais de livraison. "
            "L’équipe commerciale de PIOLET pourra vous renseigner.\n\n"
            "Je peux vérifier le *stock* ou préparer un *devis* pour les plaques."
        )
    if intent.tool == "number":
        return "Pour confirmer, dites *Je valide le devis* suivi de son numéro. Pour annuler, dites *Annuler*."
    if intent.tool == "invalid":
        return "Je peux traiter un modèle à la fois. Pouvez-vous préciser le modèle et la quantité ?"
    if (
        intent.tool == "unknown"
        and session.db.execute(
            "SELECT 1 FROM drafts WHERE chat=? AND product='wet' AND expires>?",
            (session.chat, time.time()),
        ).fetchone()
    ):
        return (
            "Je n’ai pas compris votre réponse. Pour vos plaques hydrofuges, "
            "dites *grand format* ou *compact*. Vous pouvez aussi écrire *Annuler*."
        )
    intro = (
        "Bonjour 👋 Bienvenue chez *PIOLET* !"
        if intent.tool == "help"
        else "Je n’ai pas assez d’informations pour répondre à cette question."
    )
    return (
        intro
        + "\nJe peux préparer un devis, afficher le *Catalogue* ou retrouver vos devis avec *Mes devis*."
    )


class Turn(TypedDict, total=False):
    intent: Intent
    reply: str


def node(tool):
    def run(state: Turn, runtime: Runtime[Session]):
        return {"reply": tool(runtime.context, state["intent"])}

    return run


def build():
    graph = StateGraph(Turn, context_schema=Session)
    tools = {f.__name__: f for f in (quote, confirm, cancel, catalog, history, guide)}
    for name, tool in tools.items():
        graph.add_node(name, node(tool))
        graph.add_edge(name, END)
    graph.add_conditional_edges(
        START,
        lambda t: t["intent"].tool if t["intent"].tool in tools else "guide",
        list(tools),
    )
    return graph.compile()


workflow = build()


def order(db, chat, intent):
    return workflow.invoke({"intent": intent}, context=Session(db, chat))["reply"]
