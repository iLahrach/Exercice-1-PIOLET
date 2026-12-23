CREATE TABLE IF NOT EXISTS stock(sku text PRIMARY KEY,n integer NOT NULL CHECK(n>=0));
CREATE TABLE IF NOT EXISTS quotes(chat text PRIMARY KEY,version integer,sku text,n integer,state text);
CREATE TABLE IF NOT EXISTS sales(chat text,version integer,sku text,n integer,cents integer,PRIMARY KEY(chat,version));
CREATE TABLE IF NOT EXISTS history(chat text,version integer,sku text,n integer,cents integer,state text,PRIMARY KEY(chat,version));
CREATE TABLE IF NOT EXISTS drafts(chat text PRIMARY KEY,product text,qty text,area boolean,expires bigint);
