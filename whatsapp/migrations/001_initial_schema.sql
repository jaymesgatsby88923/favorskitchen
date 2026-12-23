-- Favor's Kitchen WhatsApp: Phase 1 schema
-- Run once in the Supabase SQL editor of the NEW WhatsApp Supabase project.
--
-- Creates:
--   customers                 - one row per WhatsApp number (no passwords / registration)
--   whatsapp_messages         - inbound + outbound message log; UNIQUE wa_message_id gives idempotency
--   upsert_whatsapp_customer  - atomic "create or update customer" used by the webhook
--
-- Delivery addresses (Phase 3), orders (Phase 5) and referrals (Phase 6) come in later migrations.

create extension if not exists pgcrypto;  -- gen_random_uuid()

-- ---------------------------------------------------------------------------
-- customers
-- ---------------------------------------------------------------------------
create table if not exists public.customers (
    id                  uuid primary key default gen_random_uuid(),
    wa_id               text not null unique,          -- WhatsApp ID (phone number, digits only)
    display_name        text,                          -- WhatsApp profile name, refreshed on each message
    first_name          text,                          -- initial guess from display name; customer can correct later
    status              text not null default 'active'
                        check (status in ('active', 'blocked')),
    created_at          timestamptz not null default now(),
    last_interaction_at timestamptz not null default now()
);

comment on column public.customers.wa_id is 'WhatsApp ID from the webhook (wa_id). Identity for the customer.';

-- ---------------------------------------------------------------------------
-- whatsapp_messages
-- ---------------------------------------------------------------------------
create table if not exists public.whatsapp_messages (
    id                     uuid primary key default gen_random_uuid(),
    wa_message_id          text not null unique,       -- Meta message id (wamid...). Dedupe key.
    direction              text not null check (direction in ('inbound', 'outbound')),
    customer_id            uuid references public.customers (id) on delete set null,
    wa_id                  text not null,              -- the customer's WhatsApp ID
    phone_number_id        text not null,              -- our business Phone Number ID
    message_type           text not null,              -- text, image, audio, ...
    body                   text,                       -- text content, when applicable
    reply_to_wa_message_id text,                       -- outbound: the inbound message it answers
    status                 text not null
                           check (status in ('received', 'processed', 'ignored', 'failed', 'sent')),
    error                  text,
    wa_timestamp           timestamptz,                -- when WhatsApp says the message was sent
    created_at             timestamptz not null default now(),
    processed_at           timestamptz
);

create index if not exists whatsapp_messages_customer_created_idx
    on public.whatsapp_messages (customer_id, created_at desc);

-- Quickly find messages that were claimed but never finished, or that failed.
create index if not exists whatsapp_messages_pending_idx
    on public.whatsapp_messages (status, created_at)
    where status in ('received', 'failed');

-- ---------------------------------------------------------------------------
-- upsert_whatsapp_customer
-- Atomic insert-or-update keyed on wa_id. Returns the customer row as JSON
-- plus whether it was newly created.
-- ---------------------------------------------------------------------------
create or replace function public.upsert_whatsapp_customer(
    p_wa_id          text,
    p_display_name   text default null,
    p_interacted_at  timestamptz default now()
)
returns table (customer jsonb, created boolean)
language sql
set search_path = public
as $$
    insert into public.customers as c (wa_id, display_name, first_name, last_interaction_at)
    values (
        p_wa_id,
        nullif(trim(p_display_name), ''),
        nullif(split_part(trim(coalesce(p_display_name, '')), ' ', 1), ''),
        coalesce(p_interacted_at, now())
    )
    on conflict (wa_id) do update
        set display_name        = coalesce(excluded.display_name, c.display_name),
            first_name          = coalesce(c.first_name, excluded.first_name),
            last_interaction_at = greatest(c.last_interaction_at, excluded.last_interaction_at)
    returning to_jsonb(c.*) as customer, (c.xmax = 0) as created;
$$;

-- ---------------------------------------------------------------------------
-- Security: lock tables down. The backend uses the service_role key, which
-- bypasses RLS. With RLS enabled and no policies, the anon/authenticated keys
-- cannot read or write these tables.
-- ---------------------------------------------------------------------------
alter table public.customers enable row level security;
alter table public.whatsapp_messages enable row level security;

revoke all on function public.upsert_whatsapp_customer(text, text, timestamptz) from public, anon, authenticated;
grant execute on function public.upsert_whatsapp_customer(text, text, timestamptz) to service_role;
