/** Le fonti di nome che il motore puo' produrre (ticket 11, D3).
 *
 * Prima il tipo era `'tassonomia' | 'perche_hai_visto' | string`, che e' come dire `string`: il
 * badge del popup mostrava la stringa grezza del codice. `tema` e' la fonte piu' frequente dal
 * ticket 04 di `tema-prima` (il nome di una riga e' il tema condiviso dai suoi semi). */
export type NomeFonte = 'tema' | 'tassonomia' | 'saga' | 'keyword' | 'perche_hai_visto';

/**
 * Selettori di tipo del profilo.
 *
 * Solo `anime` esiste: «Solo Film»/«Solo Serie» sono stati rimossi dal motore
 * (`isCatalogConformant` legge solo la dimensione anime, vedi src/catalog/catalogKind.js).
 */
export interface TypeSelectors {
  anime?: 'only' | 'exclude' | null;
}

export interface CatalogKind {
  mediaSet: ('film' | 'serie')[];
  anime: 'yes' | 'no' | 'mixed' | 'agnostic';
}

export interface EngineSliders {
  tonalita?: number;
  notorieta?: number;
  cozy?: number;
  canone?: number;
}

export const DEFAULT_ENGINE_SLIDERS: EngineSliders = {
  tonalita: 0.0,
  notorieta: 0.0,
  cozy: 0.0,
  canone: 0.0,
};

export interface ArtPatterns {
  poster: string;
  background: string;
  landscape: string;
  logo: string;
  thumbnail: string;
}

export interface ArtProviderKeys {
  pictorium_u?: string;
  pictorium_key?: string;
  rpdb_key?: string;
  top_key?: string;
}

export interface ArtConfig {
  preset?: string;
  patterns: ArtPatterns;
  keys: ArtProviderKeys;
  language?: string;
  blur?: string;
  rv?: string;
  badge?: string;
}

export interface ProfileSettings {
  fastRefresh?: boolean;
  tmdbKey?: string;
  kidsMode?: boolean;
  onlyIta?: boolean;
  animeIdMode?: 'kitsu' | 'imdb';
  erdbConfig?: string;
  typeSelectors?: TypeSelectors;
  sliders?: EngineSliders;
}

export interface QueryBlock {
  strategy?: 'discovery' | 'multi_search' | 'similar' | 'manual_list';
  similar_to?: string;
  text_search?: string;
  genre_ids?: number[];
  people_list?: string[];
  keyword?: string;
  company_name?: string;
  watch_provider?: string;
  original_language?: string;
  language?: string;
  year_from?: string;
  year_to?: string;
  runtime_lte?: number;
  sort_by?: string;
  with_genres?: string;
  with_keywords?: string;
  with_cast?: string;
  with_crew?: string;
  'vote_average.gte'?: number;
  'vote_average.lte'?: number;
  'vote_count.gte'?: number;
  without_genres?: string;
  without_keywords?: string;
  certification_country?: string;
  'certification.lte'?: string;
  'with_runtime.gte'?: number;
  isAnime?: boolean;
  [key: string]: unknown;
}

export interface Catalog {
  id: string;
  name: string;
  /** La sintassi della ricerca: è la forma canonica del catalogo. */
  testo?: string;
  /** Snapshot compilato di `testo` (lo scrive il backend al salvataggio). */
  intenti?: Record<string, unknown>[];
  raw_prompt?: string;
  type: 'movie' | 'series';
  source?: string;
  filters?: Record<string, unknown>;
  queries?: QueryBlock[];
  presentation_strategy?: 'popularity';
  showEpisodeBadge?: boolean;
  emoji?: string;
  isAnime?: boolean;
}

/**
 * Dati minimi che una card catalogo deve saper mostrare.
 *
 * Li soddisfano strutturalmente sia `Catalog` sia `Preset` (il cui `type` può valere anche 'both'),
 * così la stessa card serve i cataloghi attivi e i preset da esplorare senza duplicare il markup.
 * Deliberatamente senza index signature: un campo non previsto qui deve dare errore, non passare.
 */
export interface CatalogCardData {
  id: string;
  name: string;
  type: 'movie' | 'series' | 'both';
  media?: 'movie' | 'series' | null;
  stremioType?: 'movie' | 'series' | 'anime';
  emoji?: string;
  source?: string;
  /** La sintassi (fetta 6): descrizione naturale di un catalogo scritto. */
  testo?: string;
  raw_prompt?: string;
  description?: string;
  filters?: Record<string, unknown>;
  queries?: QueryBlock[];
  isAnime?: boolean;
  tipo?: 'film' | 'serie' | 'anime' | 'bambini';
  fonte?: 'grafo' | 'watchlist' | 'creazione' | 'preset';
  attivo?: boolean;
  ordine?: number | null;
  nomeFonte?: NomeFonte | string | null;
  nome_fonte?: string | null;
  confidenza?: number | null;
  semiMembri?: ShelfMemberSeed[];
  semi_membri?: ShelfMemberSeed[];
  semiRappresentativi?: ShelfRepresentativeSeed[];
  semi_rappresentativi?: ShelfRepresentativeSeed[];
}

export type ProfileTipo = 'generale' | 'anime' | 'bambini';

export interface ProfiloAnagrafica {
  id: string;
  name: string;
  emoji?: string;
  tipo: ProfileTipo;
  sliders?: EngineSliders;
  settings?: ProfileSettings;
  attivo: boolean;
}

export interface ProfiliListResponse {
  profili: ProfiloAnagrafica[];
  attivo: string;
}

export interface CatalogoEsploraVoce {
  id: string;
  nome: string;
  tipo: 'film' | 'serie' | 'anime' | 'bambini';
  media?: 'movie' | 'series' | null;
  stremioType?: 'movie' | 'series' | 'anime';
  fonte: 'grafo' | 'watchlist' | 'creazione' | 'preset';
  attivo: boolean;
  ordine: number | null;
  emoji?: string;
  description?: string;
  nomeFonte?: NomeFonte | string | null;
  nome_fonte?: string | null;
  confidenza?: number | null;
  semiMembri?: ShelfMemberSeed[];
  semi_membri?: ShelfMemberSeed[];
  semiRappresentativi?: ShelfRepresentativeSeed[];
  semi_rappresentativi?: ShelfRepresentativeSeed[];
}

export interface CataloghiEsploraGruppi {
  suggerimenti?: CatalogoEsploraVoce[];
  watchlist?: CatalogoEsploraVoce[];
  creazioni?: CatalogoEsploraGruppiItem[];
  tutti?: CatalogoEsploraVoce[];
}

type CatalogoEsploraGruppiItem = CatalogoEsploraVoce;

export interface CataloghiEsploraResponse {
  profiloId: string;
  tipo: ProfileTipo;
  gruppi: CataloghiEsploraGruppi;
  configVersion?: string | null;
}

export interface Profile {
  id: string;
  name: string;
  /** Emoji scelta dall'utente, separata dal nome: sopravvive al rename. */
  emoji?: string;
  tipo?: ProfileTipo;
  raw_ui_state: {
    selectedPresets: string[];
    newPrompts: string[];
    presetOverrides: Record<string, unknown>;
    catalogOrder: string[];
    libraryOrder?: string[];
    heroPresetsInitialized?: boolean;
  };
  existingCatalogs: Catalog[];
  settings?: ProfileSettings;
  sliders?: EngineSliders;
}

export interface Preset {
  id: string;
  name: string;
  type: 'movie' | 'series' | 'both';
  category: string;
  emoji?: string;
  filters?: Record<string, unknown>;
  queries?: QueryBlock[];
  presentation_strategy?: 'popularity';
  showEpisodeBadge?: boolean;
  description?: string;
  isAnime?: boolean;
  kind?: CatalogKind;
}

export interface PosterItem {
  id: string;
  title: string;
  poster?: string;
  vote?: number;
  year?: number;
}

export interface AppConfig {
  profiles: Profile[];
  activeProfileId: string;
  stremioAuthKey?: string;
  traktToken?: string;
  traktRefreshToken?: string;
  configVersion?: string;
}

export interface StremioAuth {
  authKey: string;
  email: string;
  password?: string;
}

export interface MyList {
  id: string;
  name: string;
  type: 'movie' | 'series';
  prompt?: string;
  filters?: Record<string, unknown>;
  createdAt: number;
}

export interface AnalyticsData {
  aiLogs: Record<string, unknown[]>;
  /** Studi di produzione della libreria (sezione STUDI, fuori dal vettore). */
  studios?: Array<{ id: string; name: string; weight: number; type?: string }>;
  heroCatalogs?: HeroCatalogUiGroup[];
}

export interface ShelfMemberSeed {
  titolo: string;
  anno?: number;
  tmdbId?: number;
  medium?: string;
  plays?: number;
  eta_giorni?: number;
}

export interface ShelfRepresentativeSeed {
  titolo: string;
  anno?: number;
  tmdbId?: number;
  medium?: string;
  plays?: number;
  eta_giorni?: number;
}

export interface HeroCatalogUiGroup {
  id?: string;
  catalog_id?: string;
  idBase?: string;
  label?: string;
  nome?: string;
  emoji?: string;
  desc?: string;
  type?: 'movie' | 'series' | 'ai' | 'algo';
  medium?: 'movie' | 'series';
  slot?: number;
  uiType?: 'ai' | 'algo';
  anime?: boolean;
  nomeFonte?: string | null;
  nome_fonte?: string;
  confidenza?: number | null;
  semiMembri?: ShelfMemberSeed[];
  semi_membri?: ShelfMemberSeed[];
  semiRappresentativi?: ShelfRepresentativeSeed[];
  semi_rappresentativi?: ShelfRepresentativeSeed[];
}

export interface WatchHistoryItem {
  tmdbId: number;
  type: 'movie' | 'tv';
  episodesWatched: number;
  lastWatchedAt: string;
}

export interface RawProfileData {
  history: WatchHistoryItem[];
  activeCatalogs: Catalog[];
  excludedProfileIds: string[];
}

export interface SyncStatus {
  isSyncing: boolean;
  total: number;
  current: number;
  phase: string;
}

export interface TmdbMetadata {
  id?: number;
  genres?: Array<{ id: number; name: string }>;
  keywords?: { 
    keywords?: Array<{ id: number; name: string }>; 
    results?: Array<{ id: number; name: string }>;
  };
  credits?: { 
    crew?: Array<{ job: string; id: number; name: string }>;
    cast?: Array<{ id: number; name: string }>;
  };
  vote_average?: number;
  vote_count?: number;
  popularity?: number;
}

export type TmdbMetadataMap = Record<number, TmdbMetadata>;

// --- API AGENTE / CURA (/api/agent/v1) ---

export interface CuraVersioni {
  artefatto?: string | null;
  ricetta?: string | null;
  istantanea?: string | null;
}

export interface AgentStateRigaSummary {
  rowId: string;
  nome: string;
  ordine: number;
  origine: string;
  semi: number;
  stato: 'accesa' | 'spenta';
}

export interface AgentStateResponse {
  versioni?: CuraVersioni;
  profilo: {
    id: string;
    nome: string;
    tipo: ProfileTipo;
    attivo: boolean;
  };
  semi: Record<string, number>;
  righe: AgentStateRigaSummary[];
  cura: {
    versione: number;
    operazioni: number;
    aggiornataIl: string | null;
  };
  compilata: {
    il: string | null;
    durataMs: number;
    esito: 'ok' | 'errore';
    errore?: { code: string; message: string };
  } | null;
  segnaliDopo: number;
}

export interface AgentRowTitle {
  tmdbId?: number;
  id?: string | number;
  titolo?: string;
  title?: string;
  name?: string;
  anno?: number | string;
  medium?: string;
  [key: string]: unknown;
}

export interface AgentRow {
  rowId: string;
  catalog_id: string | null;
  nome: string;
  ordine: number;
  origine: string;
  stato: 'accesa' | 'spenta';
  medium: 'movie' | 'series';
  semi: number[];
  titoli: AgentRowTitle[];
}

export interface AgentRowsResponse {
  versioni?: CuraVersioni;
  righe: AgentRow[];
}

export interface CuraOperazione {
  op?: string;
  riga?: string;
  rowId?: string;
  nome?: string;
  semi?: number[];
  attiva?: boolean;
  ordine?: string[];
  [key: string]: unknown;
}

export interface AgentCuraResponse {
  versioni?: CuraVersioni;
  profileId: string;
  versione: number;
  operazioni: CuraOperazione[];
  aggiornataIl: string | null;
}

export interface AgentIstantaneaRigaSummary {
  rowId: string;
  nome: string;
  ordine: number;
  origine: string;
  stato: 'accesa' | 'spenta';
  medium: string;
  semi: number;
  titoli: number;
}

export interface AgentIstantanea {
  id: string;
  creataIl: string | null;
  durataMs: number;
  esito: 'ok' | 'errore';
  viva: boolean;
  errore?: { code: string; message: string };
  righe: AgentIstantaneaRigaSummary[];
}

export interface AgentIstantaneeResponse {
  versioni?: CuraVersioni;
  profileId: string;
  istantanee: AgentIstantanea[];
}

export interface AgentCompileResponse {
  versioni?: CuraVersioni;
  id: string;
  creataIl: string | null;
  durataMs: number;
  righe: AgentRow[];
}
