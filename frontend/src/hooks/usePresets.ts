'use client';
import { useState, useEffect } from 'react';
import { Preset } from '@/types';
import { api } from '@/lib/api';

export function usePresets() {
  const [presets, setPresets] = useState<Preset[]>([]);
  const [hasGlobalErdb, setHasGlobalErdb] = useState<boolean>(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .getPresets()
      .then((data) => {
        setPresets(data.presets ?? []);
        setHasGlobalErdb(!!data.hasGlobalErdb);
      })
      .catch(() => setError('Errore nel caricamento dei preset'))
      .finally(() => setLoading(false));
  }, []);

  const categories = [...new Set(presets.map((p) => p.category))].filter(Boolean);

  return { presets, hasGlobalErdb, loading, error, categories };
}
