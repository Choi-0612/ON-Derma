import type { ProductCategory } from './productCategories';

export type Profile = {
  concerns: string[]; primary_concern: string; makeup_discomfort: string; skin_type: string;
  skin_type_assessment?: SkinTypeSubmission | null;
  makeup_purpose: string; tools: string[]; product_category: ProductCategory | null; budget: number | null; excluded_ingredients: string[];
};
export type SkinTypeSubmission = { version: string; answers: Record<string, number | null> };
export type SkinTypeAxis = { id: string; name: string; low: string; high: string; labels: string[] };
export type SkinTypeQuestionnaire = { version: string; notice: string; source_url: string; axes: SkinTypeAxis[]; questions: { id: string; axis: string; text: string; options: string[]; scores: (number | null)[]; help: string; source: { part: number; item: number; url: string } }[] };
export type SkinTypeResult = {
  version: string; legacy: boolean; code: string | null; display_code: string; summary: string; basic_skin_type: string; notice: string;
  character: { image: string; name: string; background: string; accent: string } | null;
  axes: (SkinTypeAxis & { letter: string | null; label: string; answered: number; mean: number | null; status: 'insufficient' | 'tied' | 'borderline' | 'directional'; explanation: string })[];
};
export type ProductPreferences = { product_category: ProductCategory; budget: number | null };
export type Ingredient = { name: string; reason: string; evidence_ids: string[] };
export type Product = {
  id: string; name: string; brand: string; category: string; status?: 'verified' | 'collected'; volume: string; variant: string; price: number | null;
  image_url: string; oliveyoung_url: string; checked_at: string; ingredients_raw: string; ingredient_source_url: string;
  oliveyoung_rank: number | null; ranking_checked_at: string | null; matched_count: number; recommended_count: number;
  matched_components?: { label: string; ingredients: string[] }[];
  matched_ingredients: Ingredient[]; reason: string;
};
export type Result = {
  external_supplement?: {
    provider: string; model: string; status: 'available' | 'insufficient' | 'quota_exceeded' | 'unavailable' | 'disabled' | 'not_needed';
    gaps: string[]; unanswered: string[]; search_suggestions: string[];
    findings: { topic: string; ingredient: string; summary: string; evidence_kind: string; study_population: string; studied_formulation: string; limitations: string[]; sources: { url: string; title: string }[]; review_status: 'pending_review' }[];
    makeup_steps?: { title: string; method: string; evidence_ids: string[] }[];
    care_goals?: string[];
    merged_into_guide?: boolean;
    merged_ingredients?: string[];
    merged_makeup_count?: number;
    fallback_used?: boolean;
  } | null;
  profile: Profile;
  guide: { profile_summary: string; makeup_steps: { title: string; method: string; evidence_ids: string[] }[]; care_goals: string[]; ingredient_candidates: Ingredient[]; limitations: string[] };
  products: Product[]; product_lists: Record<'ingredients' | 'oliveyoung', Product[]>; product_notice: string;
  ingredient_coverage?: { name: string; status: string; message: string; eligible_count: number; shown_count: number }[];
  evidence: { record_id: string; dataset: string; question: string; answer: string; sources: unknown[]; quality_status: string }[];
};
export type Job = { id: string; kind: string; status: string; phase: string; result: Result | { answer: string } | null; error: string | null; profile_version: number };
export type ChatMessage = { id: number; role: string; content: string };
export type Session = { id: string; profile: Profile | null; profile_version: number; analyses: Job[]; messages: ChatMessage[] };
export type Health = { ai: string; knowledge_records: number; verified_products: number; error: string | null };
export type SocialProvider = 'kakao' | 'naver' | 'google';
export type User = { id: string; email: string | null; name: string; provider: SocialProvider | 'email' };
export type OAuthProvider = { id: SocialProvider; name: string; enabled: boolean };
export type AuthResponse = { user: User | null; session_id: string | null };

export type RecentSession = { id: string; title: string; has_profile: boolean; has_guide: boolean; expires_at: string };
