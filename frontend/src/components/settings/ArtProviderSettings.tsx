'use client';

import { useState, useEffect } from 'react';
import { ArtConfig, ArtPatterns, ArtProviderKeys } from '@/types';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { api } from '@/lib/api';
import { Image as ImageIcon, Loader2, CheckCircle2, ChevronDown, ChevronUp, Save } from 'lucide-react';

const EMPTY_PATTERNS: ArtPatterns = {
  poster: '',
  background: '',
  landscape: '',
  logo: '',
  thumbnail: '',
};

const EMPTY_KEYS: ArtProviderKeys = {
  pictorium_u: '',
  pictorium_key: '',
  rpdb_key: '',
  top_key: '',
};

const DEFAULT_ART_CONFIG: ArtConfig = {
  preset: '',
  patterns: { ...EMPTY_PATTERNS },
  keys: { ...EMPTY_KEYS },
  language: 'it-IT',
  blur: 'false',
  rv: '',
  badge: '',
};

const PRESETS: Record<string, { label: string; patterns: ArtPatterns }> = {
  '': {
    label: 'Nessuno (TMDB)',
    patterns: { ...EMPTY_PATTERNS },
  },
  pictorium: {
    label: 'Pictorium (ElfHosted)',
    patterns: {
      poster: 'https://pictorium.elfhosted.com/api/poster/{type}/{tmdb_id|imdb_id}?u={pictorium_u}&api_key={pictorium_key}&rv={rv?}&fmt=jpeg',
      background: '',
      landscape: '',
      logo: '',
      thumbnail: 'https://pictorium.elfhosted.com/api/thumbnail/tv/{tmdb_id}/season/{season}/episode/{episode}?still={thumbnail?}&w=320&badges=both&blur={blur}&u={pictorium_u}&api_key={pictorium_key}&rv={rv?}&fmt=jpeg',
    },
  },
  rpdb: {
    label: 'RPDB (RatingPosterDB)',
    patterns: {
      poster: 'https://api.ratingposterdb.com/{rpdb_key}/imdb/poster-default/{imdb_id}.jpg?fallback=true',
      background: 'https://api.ratingposterdb.com/{rpdb_key}/imdb/backdrop-default/{imdb_id}.jpg?fallback=true',
      landscape: '',
      logo: '',
      thumbnail: '',
    },
  },
  top: {
    label: 'TOP Posters',
    patterns: {
      poster: 'https://api.top-streaming.stream/{top_key}/imdb/poster-default/{imdb_id}.jpg?fallback=true',
      background: '',
      landscape: '',
      logo: '',
      thumbnail: '',
    },
  },
};

const PATTERN_FIELDS: Array<{ key: keyof ArtPatterns; label: string; placeholder: string }> = [
  { key: 'poster', label: 'Poster', placeholder: 'Vuoto = poster TMDB' },
  { key: 'background', label: 'Background', placeholder: 'Vuoto = backdrop TMDB' },
  { key: 'landscape', label: 'Landscape', placeholder: 'Vuoto = usa {shape} dal pattern poster (se presente)' },
  { key: 'logo', label: 'Logo', placeholder: 'Vuoto = logo TMDB' },
  { key: 'thumbnail', label: 'Miniatura episodio', placeholder: 'Vuoto = still TMDB' },
];

const PLACEHOLDER_LEGEND: Array<{ group: string; items: string }> = [
  { group: 'ID (non encodati)', items: '{id} {imdb_id} {tmdb_id} {tvdb_id} {mal_id} {kitsu_id} {anilist_id} {anidb_id} {type}' },
  { group: 'Lingua', items: '{language} (it-IT) {language_short} (it)' },
  { group: 'Episodio', items: '{season} {episode} {blur} {thumbnail} (encoded) {title} (encoded) {release_date}' },
  { group: 'Extra', items: '{badge} {rv} {shape} (poster | landscape | square)' },
  { group: 'Chiavi', items: '{pictorium_u} {pictorium_key} {rpdb_key} {top_key} {tmdb_key}' },
  { group: 'Modificatori', items: '{x?} (opzionale, si svuota se manca) · {a|b} (primo disponibile)' },
];

interface ArtProviderSettingsProps {
  initialArtConfig?: ArtConfig | null;
  onSaved?: (artConfig: ArtConfig) => void;
}

function normalizeState(raw?: ArtConfig | null): ArtConfig {
  if (!raw) {
    return {
      ...DEFAULT_ART_CONFIG,
      patterns: { ...EMPTY_PATTERNS },
      keys: { ...EMPTY_KEYS },
    };
  }
  return {
    preset: raw.preset ?? '',
    patterns: {
      ...EMPTY_PATTERNS,
      ...(raw.patterns ?? {}),
    },
    keys: {
      ...EMPTY_KEYS,
      ...(raw.keys ?? {}),
    },
    language: raw.language || 'it-IT',
    blur: raw.blur || 'false',
    rv: raw.rv ?? '',
    badge: raw.badge ?? '',
  };
}

export function ArtProviderSettings({ initialArtConfig, onSaved }: ArtProviderSettingsProps) {
  const [config, setConfig] = useState<ArtConfig>(() => normalizeState(initialArtConfig));
  const [showLegend, setShowLegend] = useState(false);
  const [saving, setSaving] = useState(false);
  const [savedOk, setSavedOk] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    setConfig(normalizeState(initialArtConfig));
  }, [initialArtConfig]);

  const handlePresetChange = (presetId: string) => {
    const preset = PRESETS[presetId];
    if (!preset) {
      setConfig((prev) => ({ ...prev, preset: presetId }));
      return;
    }
    setSavedOk(false);
    setConfig((prev) => ({
      ...prev,
      preset: presetId,
      patterns: { ...preset.patterns },
    }));
  };

  const handlePatternChange = (key: keyof ArtPatterns, value: string) => {
    setSavedOk(false);
    setConfig((prev) => ({
      ...prev,
      preset: prev.preset === '' ? '' : 'custom',
      patterns: {
        ...prev.patterns,
        [key]: value,
      },
    }));
  };

  const handleKeyChange = (key: keyof ArtProviderKeys, value: string) => {
    setSavedOk(false);
    setConfig((prev) => ({
      ...prev,
      keys: {
        ...prev.keys,
        [key]: value,
      },
    }));
  };

  const handleSave = async () => {
    setSaving(true);
    setError('');
    setSavedOk(false);
    try {
      const res = await api.configure({ artConfig: config });
      const saved: ArtConfig = normalizeState(res?.artConfig ?? config);
      setConfig(saved);
      setSavedOk(true);
      if (onSaved) onSaved(saved);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Errore durante il salvataggio dei pattern arte.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <section className="md:col-span-2 rounded-xl border border-marrow-light/10 bg-white/40 p-3 sm:p-5 space-y-4 shadow-sm">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
        <div className="flex items-center gap-2 text-primary">
          <ImageIcon className="h-4.5 w-4.5" />
          <div>
            <h3 className="text-sm font-black uppercase tracking-widest">Poster &amp; Arte (URL Pattern)</h3>
            <p className="text-xs text-marrow-light font-medium">
              Configurazione globale dell&apos;account. Pattern vuoto = arte TMDB standard.
            </p>
          </div>
        </div>
        <Button
          size="sm"
          onClick={handleSave}
          disabled={saving}
          className="bg-primary text-white hover:bg-accent font-bold text-xs min-h-[38px]"
        >
          {saving ? <Loader2 className="h-3.5 w-3.5 animate-spin mr-1.5" /> : <Save className="h-3.5 w-3.5 mr-1.5" />}
          Salva arte
        </Button>
      </div>

      {/* Preset selector */}
      <div className="space-y-1.5">
        <Label className="text-xs font-black uppercase tracking-wider text-marrow-deep">Preset provider</Label>
        <div className="flex flex-wrap gap-2">
          {Object.entries(PRESETS).map(([id, preset]) => {
            const active = config.preset === id;
            return (
              <button
                key={id || 'none'}
                type="button"
                onClick={() => handlePresetChange(id)}
                className={`px-3 py-1.5 rounded-lg text-xs font-bold border transition-all ${
                  active
                    ? 'bg-primary text-white border-primary shadow-sm'
                    : 'bg-white/70 text-marrow-deep border-marrow-light/20 hover:bg-white'
                }`}
              >
                {preset.label}
              </button>
            );
          })}
        </div>
      </div>

      {/* Provider keys & options */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
        <div className="space-y-1">
          <Label htmlFor="art-pictorium-u" className="text-[11px] font-bold uppercase tracking-wider text-marrow-light">
            Pictorium u
          </Label>
          <Input
            id="art-pictorium-u"
            value={config.keys.pictorium_u ?? ''}
            onChange={(e) => handleKeyChange('pictorium_u', e.target.value)}
            placeholder="Spazio / utente"
            className="bg-white/70 text-xs"
          />
        </div>
        <div className="space-y-1">
          <Label htmlFor="art-pictorium-key" className="text-[11px] font-bold uppercase tracking-wider text-marrow-light">
            Pictorium key
          </Label>
          <Input
            id="art-pictorium-key"
            value={config.keys.pictorium_key ?? ''}
            onChange={(e) => handleKeyChange('pictorium_key', e.target.value)}
            placeholder="API key Pictorium"
            className="bg-white/70 text-xs"
          />
        </div>
        <div className="space-y-1">
          <Label htmlFor="art-rpdb-key" className="text-[11px] font-bold uppercase tracking-wider text-marrow-light">
            RPDB key
          </Label>
          <Input
            id="art-rpdb-key"
            value={config.keys.rpdb_key ?? ''}
            onChange={(e) => handleKeyChange('rpdb_key', e.target.value)}
            placeholder="API key RPDB"
            className="bg-white/70 text-xs"
          />
        </div>
        <div className="space-y-1">
          <Label htmlFor="art-top-key" className="text-[11px] font-bold uppercase tracking-wider text-marrow-light">
            TOP Posters key
          </Label>
          <Input
            id="art-top-key"
            value={config.keys.top_key ?? ''}
            onChange={(e) => handleKeyChange('top_key', e.target.value)}
            placeholder="API key TOP"
            className="bg-white/70 text-xs"
          />
        </div>
        <div className="space-y-1">
          <Label htmlFor="art-rv" className="text-[11px] font-bold uppercase tracking-wider text-marrow-light">
            Revisione (rv)
          </Label>
          <Input
            id="art-rv"
            value={config.rv ?? ''}
            onChange={(e) => {
              setSavedOk(false);
              setConfig((prev) => ({ ...prev, rv: e.target.value }));
            }}
            placeholder="es. 370ace94fb"
            className="bg-white/70 text-xs"
          />
        </div>
        <div className="grid grid-cols-2 gap-2">
          <div className="space-y-1">
            <Label htmlFor="art-lang" className="text-[11px] font-bold uppercase tracking-wider text-marrow-light">
              Lingua
            </Label>
            <Input
              id="art-lang"
              value={config.language ?? 'it-IT'}
              onChange={(e) => {
                setSavedOk(false);
                setConfig((prev) => ({ ...prev, language: e.target.value }));
              }}
              placeholder="it-IT"
              className="bg-white/70 text-xs"
            />
          </div>
          <div className="space-y-1">
            <Label htmlFor="art-blur" className="text-[11px] font-bold uppercase tracking-wider text-marrow-light">
              Blur
            </Label>
            <Input
              id="art-blur"
              value={config.blur ?? 'false'}
              onChange={(e) => {
                setSavedOk(false);
                setConfig((prev) => ({ ...prev, blur: e.target.value }));
              }}
              placeholder="false"
              className="bg-white/70 text-xs"
            />
          </div>
        </div>
      </div>

      {/* 5 pattern fields */}
      <div className="space-y-2.5 pt-2 border-t border-marrow-light/10">
        {PATTERN_FIELDS.map(({ key, label, placeholder }) => (
          <div key={key} className="space-y-1">
            <Label htmlFor={`art-pattern-${key}`} className="text-xs font-bold text-marrow-deep">
              {label}
            </Label>
            <Input
              id={`art-pattern-${key}`}
              value={config.patterns[key] ?? ''}
              onChange={(e) => handlePatternChange(key, e.target.value)}
              placeholder={placeholder}
              className="bg-white/70 font-mono text-xs"
            />
          </div>
        ))}
      </div>

      {/* Placeholder legend */}
      <div className="pt-2 border-t border-marrow-light/10">
        <button
          type="button"
          onClick={() => setShowLegend((v) => !v)}
          className="flex items-center gap-1.5 text-xs font-bold text-primary hover:underline"
        >
          {showLegend ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
          Legenda placeholder
        </button>
        {showLegend && (
          <div className="mt-2 rounded-lg bg-white/60 border border-marrow-light/10 p-3 space-y-1.5 text-[11px]">
            {PLACEHOLDER_LEGEND.map((row) => (
              <div key={row.group}>
                <span className="font-black text-marrow-deep">{row.group}: </span>
                <span className="font-mono text-marrow-light break-words">{row.items}</span>
              </div>
            ))}
            <p className="text-marrow-light pt-1">
              Placeholder obbligatorio mancante = intera URL scartata, fallback automatico su TMDB.
            </p>
          </div>
        )}
      </div>

      {error && (
        <div className="rounded-lg border border-destructive/20 bg-destructive/10 p-2.5">
          <p className="text-xs text-destructive">{error}</p>
        </div>
      )}

      {savedOk && (
        <div className="flex items-center gap-1.5 text-xs font-bold text-success">
          <CheckCircle2 className="h-4 w-4 shrink-0" />
          Configurazione arte salvata.
        </div>
      )}
    </section>
  );
}
