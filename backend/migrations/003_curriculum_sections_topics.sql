-- Curriculum sections + topics (syllabus restructure)
-- Additive only: does not touch curriculum_weeks / curriculum_week_recipes /
-- class_sessions yet — class scheduling attachment is still pending, so those
-- tables and their RLS policies stay as-is until that's decided.
-- Run once in Supabase SQL Editor.

-- ------------------------------------------------------------
-- Tables
-- ------------------------------------------------------------

CREATE TABLE public.curriculum_sections (
  section_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  curriculum_id uuid NOT NULL REFERENCES public.curricula(curriculum_id) ON DELETE CASCADE,
  title text NOT NULL,
  description text,
  sort_order integer NOT NULL DEFAULT 0,
  status text NOT NULL DEFAULT 'draft',
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX idx_curriculum_sections_curriculum ON public.curriculum_sections(curriculum_id);

CREATE TABLE public.curriculum_topics (
  topic_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  section_id uuid NOT NULL REFERENCES public.curriculum_sections(section_id) ON DELETE CASCADE,
  title text NOT NULL,
  info text,
  recipe_id uuid REFERENCES public.recipes(recipe_id) ON DELETE SET NULL,
  sort_order integer NOT NULL DEFAULT 0,
  status text NOT NULL DEFAULT 'draft',
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX idx_curriculum_topics_section ON public.curriculum_topics(section_id);
CREATE INDEX idx_curriculum_topics_recipe ON public.curriculum_topics(recipe_id);

-- ------------------------------------------------------------
-- Row Level Security
-- ------------------------------------------------------------

ALTER TABLE public.curriculum_sections ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.curriculum_topics ENABLE ROW LEVEL SECURITY;

-- curriculum_sections
CREATE POLICY curriculum_sections_admin_all
  ON public.curriculum_sections FOR ALL
  USING (
    EXISTS (
      SELECT 1 FROM public.users u
      WHERE u.user_id = auth.uid() AND u.role = 'admin'
    )
  )
  WITH CHECK (
    EXISTS (
      SELECT 1 FROM public.users u
      WHERE u.user_id = auth.uid() AND u.role = 'admin'
    )
  );

CREATE POLICY curriculum_sections_student_read_enrolled
  ON public.curriculum_sections FOR SELECT
  USING (
    status = 'published'
    AND EXISTS (
      SELECT 1
      FROM public.enrollments e
      WHERE e.curriculum_id = curriculum_sections.curriculum_id
        AND e.student_id = auth.uid()
        AND e.status = 'active'
    )
  );

-- curriculum_topics
CREATE POLICY curriculum_topics_admin_all
  ON public.curriculum_topics FOR ALL
  USING (
    EXISTS (
      SELECT 1 FROM public.users u
      WHERE u.user_id = auth.uid() AND u.role = 'admin'
    )
  )
  WITH CHECK (
    EXISTS (
      SELECT 1 FROM public.users u
      WHERE u.user_id = auth.uid() AND u.role = 'admin'
    )
  );

CREATE POLICY curriculum_topics_student_read_enrolled
  ON public.curriculum_topics FOR SELECT
  USING (
    status = 'published'
    AND EXISTS (
      SELECT 1
      FROM public.curriculum_sections cs
      JOIN public.enrollments e ON e.curriculum_id = cs.curriculum_id
      WHERE cs.section_id = curriculum_topics.section_id
        AND e.student_id = auth.uid()
        AND e.status = 'active'
    )
  );
