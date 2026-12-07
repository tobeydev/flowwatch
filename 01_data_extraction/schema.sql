-- Block timestamp cache, so we never fetch the same block twice
CREATE TABLE IF NOT EXISTS blocks (
    block_number    BIGINT PRIMARY KEY,
    block_timestamp TIMESTAMPTZ NOT NULL
);

-- Raw USDC transfers to/from a tracked protocol address
CREATE TABLE IF NOT EXISTS raw_transfers (
    tx_hash         TEXT        NOT NULL,
    log_index       INT         NOT NULL,
    protocol_id     TEXT        NOT NULL,
    token_address   TEXT        NOT NULL,
    block_number    BIGINT      NOT NULL,
    block_timestamp TIMESTAMPTZ NOT NULL,
    from_address    TEXT        NOT NULL,
    to_address      TEXT        NOT NULL,
    amount_raw      NUMERIC(78, 0) NOT NULL,   -- raw units; USDC has 6 decimals
    direction       TEXT        NOT NULL CHECK (direction IN ('in', 'out')),
    ingested_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (tx_hash, log_index)           -- makes re-runs idempotent
);

CREATE INDEX IF NOT EXISTS idx_raw_transfers_proto_time
    ON raw_transfers (protocol_id, block_timestamp);

-- Lets backfills resume after a failure
CREATE TABLE IF NOT EXISTS ingestion_state (
    protocol_id          TEXT PRIMARY KEY,
    last_block_processed BIGINT NOT NULL,
    updated_at           TIMESTAMPTZ NOT NULL DEFAULT now()
);