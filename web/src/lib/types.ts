export type DiscoveryTier = "GOLD" | "VERIFIED" | "PROVISIONAL";

export type NumericOrSpecial = number | "Infinity" | "-Infinity" | "NaN" | null;

export interface SourceMetadata {
  ra: number;
  dec: number;
  parallax: number;
  phot_g_mean_mag: number;
  bp_rp: number;
  ruwe: number;
  astrometric_excess_noise: number;
  ipd_gof_harmonic_amplitude?: number;
  m1?: number;
  teff_gspphot?: number;
  sb1_period?: number;
  sb1_eccentricity?: number;
  sb1_t_periastron?: number;
  sb1_k1?: number;
  sb1_mass_function?: number;
}

export interface Sb1Metadata {
  period?: number;
  sb1_period?: number;
  eccentricity?: number;
  sb1_eccentricity?: number;
  t_periastron?: number;
  sb1_t_periastron?: number;
  k1?: number;
  sb1_k1?: number;
  semi_amplitude_kms?: number;
  mass_function?: number;
  sb1_mass_function?: number;
  a0_mas?: number;
  a0_error?: number;
  a0_sini?: number;
  a1_sini?: number;
  inclination?: number;
  inclination_error?: number;
  dilution_ratio?: number | null;
  m2_dyn_msun?: number | null;
  dbic_vs_single?: number;
  [key: string]: unknown;
}

export interface PosteriorInterval {
  p16?: number;
  p50?: number;
  p84?: number;
  q16?: number;
  q50?: number;
  q84?: number;
  median?: number;
  plus?: number;
  minus?: number;
  hi?: number;
  lo?: number;
}

export interface PosteriorSummary {
  method?: string;
  sampler?: string;
  n_samples?: number;
  n_draws?: number;
  ess?: number;
  ess_min?: number;
  acceptance_rate?: number | null;
  param_names?: string[];
  parameters?: string[];
  names?: string[];
  corr_matrix?: number[][];
  correlation_matrix?: number[][];
  quantiles?: Record<string, PosteriorInterval>;
  intervals?: Record<string, PosteriorInterval>;
  percentiles?: Record<string, PosteriorInterval>;
  [key: string]: unknown;
}

export interface StellarParameters {
  ra?: number | null;
  dec?: number | null;
  parallax?: number | null;
  parallax_error?: number | null;
  pmra?: number | null;
  pmdec?: number | null;
  phot_g_mean_mag?: number | null;
  bp_rp?: number | null;
  ruwe?: number | null;
  teff_gspphot?: number | null;
  logg_gspphot?: number | null;
  mh_gspphot?: number | null;
  mass_flame?: number | null;
  mass_gspphot?: number | null;
  ag_gspphot?: number | null;
  distance_gspphot?: number | null;
  radial_velocity?: number | null;
  radial_velocity_error?: number | null;
  [key: string]: unknown;
}

export type VerificationStatus = "PASS" | "WARN" | "FAIL";

export interface VerificationCheck {
  name: string;
  label: string;
  status: VerificationStatus;
  value: string;
  threshold: string;
  detail: string;
  metrics?: Record<string, unknown>;
}

export interface DarkExclusion {
  dilution_ratio: number;
  sigma_dilution: number;
  mass_ratio_q: number;
  expected_dil_single_ms: number;
  expected_dil_binary_ms: number;
  dark_sigma_single: number;
  dark_sigma_binary: number;
  is_dark_compact: boolean;
}

export interface NeighborEntry {
  neighbor_source_id: string | number;
  sep_arcsec: number;
  neighbor_g: number;
  delta_g: number;
}

export interface NeighborBlend {
  target_g?: number | null;
  radius_arcsec: number;
  n_neighbors: number;
  nearest_sep_arcsec: number | null;
  nearest_delta_g: number | null;
  nearest_neighbor_source_id?: string | number | null;
  nearest_neighbor_g?: number | null;
  blend_risk: "NONE" | "LOW" | "MODERATE" | "HIGH" | string;
  neighbors?: NeighborEntry[];
}

export interface NssStatus {
  nss_tables: string[];
  nss_solution_types: string[];
  publication_status:
    | "UNMODELED"
    | "ACCEL_UPGRADED"
    | "SB1_UPGRADED"
    | "PUBLISHED_ASTRO"
    | "VIM_FLAGGED"
    | string;
}

export interface MultiWavelengthUv {
  galex_matched?: boolean;
  fuv_mag?: number | null;
  nuv_mag?: number | null;
  fuv_minus_nuv?: number | null;
  nuv_minus_g?: number | null;
  sep_arcsec?: number | null;
}

export interface MultiWavelengthIr {
  tmass_matched?: boolean;
  j_mag?: number | null;
  h_mag?: number | null;
  k_mag?: number | null;
  tmass_qflg?: string | null;
  allwise_matched?: boolean;
  w1_mag?: number | null;
  w2_mag?: number | null;
  w3_mag?: number | null;
  j_minus_k?: number | null;
  w1_minus_w2?: number | null;
  w2_minus_w3?: number | null;
  g_minus_k?: number | null;
}

export interface MultiWavelengthXray {
  matched?: boolean;
  erass1_matched?: boolean;
  rxs2_matched?: boolean;
  catalog?: string | null;
  sep_arcsec?: number | null;
  flux?: number | null;
}

export interface MultiWavelengthVariability {
  tess_eb_matched?: boolean;
  asassn_matched?: boolean;
  asassn_type?: string | null;
  asassn_period?: number | null;
  is_eclipsing_binary?: boolean;
}

export interface MultiWavelengthSpectroscopy {
  sb9_matched?: boolean;
  sb9_period?: number | null;
  apogee_matched?: boolean;
  lamost_matched?: boolean;
  lamost_obsid?: string | number | null;
}

export interface MultiWavelengthData {
  source_id?: string | number;
  target_g?: number | null;
  uv?: MultiWavelengthUv | null;
  ir?: MultiWavelengthIr | null;
  xray?: MultiWavelengthXray | null;
  variability?: MultiWavelengthVariability | null;
  spectroscopy?: MultiWavelengthSpectroscopy | null;
  catalogs_queried?: string[];
  catalogs_matched?: string[];
  sed_interpretation?: string | null;
  flags?: Record<string, unknown>;
}

export interface VerificationReport {
  overall_status: VerificationStatus;
  n_pass: number;
  n_warn: number;
  n_fail: number;
  checks: VerificationCheck[];
  dark_exclusion?: DarkExclusion | null;
  neighbor_blend?: NeighborBlend | null;
  nss_status?: NssStatus | null;
  multiwavelength?: MultiWavelengthData | null;
  companion_class?: string | null;
}

export interface Discovery {
  source_id: string;
  designation?: string | null;
  custom_name?: string | null;
  niche: string;
  mode: "joint" | "triple" | "astro" | "rv_only" | "sb1_seeded" | string;
  passed: boolean;
  tier: DiscoveryTier;
  classification: string;
  rv_confirmed: boolean;
  nss_verified: boolean;
  simbad_id: string | null;
  simbad_otype: string | null;
  simbad_sp_type: string | null;
  simbad_known_binary: boolean;
  loto_max_sigma: number | null;
  loto_max_dp_rel: number | null;
  loto_max_de: number | null;
  reasons: string[];
  metadata: SourceMetadata;
  fitted_at: string;
  period: number;
  period_error: number;
  eccentricity: number;
  eccentricity_error: number;
  t_periastron: number;
  t_periastron_error: number;
  semi_major_axis: number;
  semi_major_axis_error: number;
  inclination: number;
  inclination_error: number;
  arg_periastron: number;
  arg_periastron_error: number;
  pos_ascending_node: number;
  pos_ascending_node_error: number;
  parallax: number;
  parallax_error: number;
  pmra: number;
  pmra_error: number;
  pmdec: number;
  pmdec_error: number;
  mass_function: number;
  mass_function_error: number;
  jitter: number;
  rms_mas: number;
  single_star_rms_mas: number;
  n_transits: number;
  n_ccd_kept: number;
  n_ccd_total: number;
  tuwe_single: number;
  tuwe_orbit: number;
  dbic: number;
  dbic_vs_single: number;
  dbic_vs_accel: number;
  dbic_vs_jerk: number;
  max_phase_gap: number;
  n_cycles: number;
  significance: number;
  alias_dbic: NumericOrSpecial;
  gamma_kms?: number;
  gamma_kms_error?: number;
  semi_amplitude_kms?: number;
  rv_dbic_vs_const?: number;
  rv_jitter_kms?: number;
  rv_rms_kms?: number;
  n_rv?: number;
  accel_ra?: number;
  accel_ra_error?: number;
  accel_dec?: number;
  accel_dec_error?: number;
  accel_mag?: number;
  dbic_vs_orbit12?: number;
  m1?: number;
  m2?: number;
  m2_error?: number;
  dilution_ratio?: number | null;
  m2_dyn_msun?: number | null;
  residual_2nd_dbic?: number | null;
  sb1_metadata?: Sb1Metadata | null;
  posterior?: PosteriorSummary | null;
  stellar_params?: StellarParameters | null;
  verification?: VerificationReport | null;
  elapsed_s: number;
  plot_path: string;
  plot_url: string;
}

export interface RejectedCandidate {
  source_id: string;
  niche: string;
  mode: string;
  passed: boolean;
  tier: string;
  reasons: string[];
  period: number;
  significance: number;
  dbic_vs_single: number;
  dbic_vs_jerk: number;
  tuwe_single: number;
  tuwe_orbit: number;
  eccentricity: number;
}

export interface NicheBreakdown {
  name: string;
  passed: number;
  rejected: number;
  queued: number;
  screened: number;
  total: number;
}

export interface CatalogSummary {
  totalTargets: number;
  totalNiches: number;
  screened: number;
  passed: number;
  rejected: number;
  queuedTotal: number;
  unpublishedInSimbad: number;
  tiers: {
    GOLD: number;
    VERIFIED: number;
    PROVISIONAL: number;
  };
  queued: Record<string, number>;
}

export interface CatalogPayload {
  latestFittedAt: string | null;
  loadedAt: string;
  summary: CatalogSummary;
  niches: NicheBreakdown[];
  discoveries: Discovery[];
  rejected: RejectedCandidate[];
}
