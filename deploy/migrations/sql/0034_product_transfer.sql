-- 0034 — the platform holds a product's bytes once its station sends them (D-392)
--
-- Until MSP 0.4 a product was metadata: `products` records what a station
-- declared it holds, and the bytes stayed on the station (D-029, D-176). A
-- station may now send a product it declared, by its hash, and the platform
-- keeps the bytes content-addressed under its products directory. This table
-- is the record that it does.
--
-- One row per hash, not per declaration: the same bytes are one file however
-- many receptions declared them. "Does the platform hold this product?" is a
-- join from `products` on `sha256`. `products` itself is unchanged, and stays
-- the record of what each station said it held.
--
-- `station_id` and `simulated` are the first sender's, taken from that
-- station's own declaration, so a simulated station's upload is labelled as
-- simulated here as everywhere else (rule 5).

create table product_blobs (
    sha256      bytea       primary key check (length(sha256) = 32),
    size_bytes  bigint      not null check (size_bytes >= 0),
    station_id  text        not null references stations (station_id),
    simulated   boolean     not null,
    stored_at   timestamptz not null default now()
);

comment on table product_blobs is
    'Products whose bytes the platform holds, by sha256 (D-392). The file is <products dir>/<hex[0:2]>/<hex>.';
