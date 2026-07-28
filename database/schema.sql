create table if not exists public.reports (
    id uuid primary key default gen_random_uuid(),
    topic text not null,
    report_content text not null,
    pdf_filename text,
    created_at timestamptz not null default now()
);

alter table public.reports enable row level security;
grant select, insert on public.reports to service_role;
