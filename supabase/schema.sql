-- ResearchPilot — Supabase PostgreSQL Schema & Row-Level Security
-- Compatible with Supabase Postgres 15+ and Supabase Storage.

create extension if not exists "pgcrypto";

-- 1. Researcher Profiles
create table if not exists public.researcher_profiles (
    id uuid primary key default gen_random_uuid(),
    owner_id text not null unique,
    full_name text not null default 'Undergraduate Researcher',
    education_level text not null,
    academic_background text not null,
    programming_skills jsonb not null default '[]'::jsonb,
    math_knowledge text not null,
    ml_knowledge text not null,
    research_interests jsonb not null default '[]'::jsonb,
    weekly_hours integer not null check (weekly_hours > 0 and weekly_hours <= 100),
    gpu_resources text not null,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

-- 2. Papers (Both Discovered Open-Access Papers & Uploaded Personal PDFs)
create table if not exists public.papers (
    id uuid primary key default gen_random_uuid(),
    owner_id text not null,
    source text not null check (source in ('upload', 'openalex', 'arxiv', 'semantic_scholar')),
    external_id text,
    doi text,
    title text not null,
    abstract text,
    authors jsonb not null default '[]'::jsonb,
    publication_year integer,
    venue text,
    pdf_url text,
    storage_path text,
    is_open_access boolean not null default false,
    processing_status text not null default 'pending'
        check (processing_status in ('pending', 'queued', 'processing', 'completed', 'metadata_only', 'failed')),
    processing_stage text,
    processing_error text,
    page_count integer default 0,
    ocr_pages_count integer default 0,
    sections jsonb not null default '[]'::jsonb,
    extracted_info jsonb not null default '{}'::jsonb,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create index if not exists idx_papers_owner on public.papers(owner_id);
create index if not exists idx_papers_status on public.papers(processing_status);

-- 3. Semantic Chunks (Page-Number Preserved)
create table if not exists public.paper_chunks (
    id uuid primary key default gen_random_uuid(),
    paper_id uuid not null references public.papers(id) on delete cascade,
    owner_id text not null,
    chunk_index integer not null,
    page_number integer not null check (page_number >= 1),
    section_name text not null default 'Body',
    text text not null,
    token_count integer not null default 0,
    faiss_vector_id integer,
    scibert_role text,
    entities jsonb not null default '[]'::jsonb,
    created_at timestamptz not null default now()
);

create index if not exists idx_chunks_paper on public.paper_chunks(paper_id);
create index if not exists idx_chunks_owner on public.paper_chunks(owner_id);

-- 4. Saved Analyses (Comparisons, Gap Reports, Feasibility Assessments)
create table if not exists public.analysis_reports (
    id uuid primary key default gen_random_uuid(),
    owner_id text not null,
    report_type text not null check (report_type in ('comparison', 'gap_exploration', 'feasibility')),
    paper_ids jsonb not null default '[]'::jsonb,
    input_payload jsonb not null default '{}'::jsonb,
    result_payload jsonb not null default '{}'::jsonb,
    created_at timestamptz not null default now()
);

create index if not exists idx_reports_owner on public.analysis_reports(owner_id);

-- Row-Level Security (Owner Isolation)
alter table public.researcher_profiles enable row level security;
alter table public.papers enable row level security;
alter table public.paper_chunks enable row level security;
alter table public.analysis_reports enable row level security;

create policy "owner_profiles_rw" on public.researcher_profiles
    for all using (auth.uid()::text = owner_id) with check (auth.uid()::text = owner_id);

create policy "owner_papers_rw" on public.papers
    for all using (auth.uid()::text = owner_id) with check (auth.uid()::text = owner_id);

create policy "owner_chunks_rw" on public.paper_chunks
    for all using (auth.uid()::text = owner_id) with check (auth.uid()::text = owner_id);

create policy "owner_reports_rw" on public.analysis_reports
    for all using (auth.uid()::text = owner_id) with check (auth.uid()::text = owner_id);

-- Supabase Storage Bucket for Uploaded & Fetched PDFs
insert into storage.buckets (id, name, public)
values ('research-papers', 'research-papers', false)
on conflict (id) do nothing;

create policy "owner_storage_read" on storage.objects
    for select using (bucket_id = 'research-papers' and (storage.foldername(name))[1] = auth.uid()::text);

create policy "owner_storage_insert" on storage.objects
    for insert with check (bucket_id = 'research-papers' and (storage.foldername(name))[1] = auth.uid()::text);

create policy "owner_storage_delete" on storage.objects
    for delete using (bucket_id = 'research-papers' and (storage.foldername(name))[1] = auth.uid()::text);
