'use client';
import { useState, useEffect, useCallback } from 'react';
import { api } from '@/lib/api';
import {
  AgentCuraResponse,
  AgentRowsResponse,
  AgentStateResponse,
} from '@/types';

export function useCura(profileId?: string) {
  const [available, setAvailable] = useState<boolean>(false);
  const [checked, setChecked] = useState<boolean>(false);
  const [loading, setLoading] = useState<boolean>(false);
  const [busy, setBusy] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [state, setState] = useState<AgentStateResponse | null>(null);
  const [rows, setRows] = useState<AgentRowsResponse | null>(null);
  const [cure, setCure] = useState<AgentCuraResponse | null>(null);

  const refresh = useCallback(async () => {
    if (!profileId) return;
    setLoading(true);
    setError(null);
    try {
      const st = (await api.agentGetState(profileId)) as AgentStateResponse;
      setState(st);
      setAvailable(true);
      setChecked(true);

      const [r, c] = await Promise.all([
        api.agentGetRows(profileId).catch(() => null),
        api.agentGetCure(profileId).catch(() => null),
      ]);
      if (r) setRows(r as AgentRowsResponse);
      if (c) setCure(c as AgentCuraResponse);
    } catch (err: any) {
      // Se AGENT_API è spento le rotte rispondono 404: la sezione si nasconde senza errori.
      if (err?.status === 404) {
        setAvailable(false);
        setChecked(true);
        setState(null);
        setRows(null);
        setCure(null);
        setError(null);
      } else {
        setChecked(true);
        setError(err?.message || 'Impossibile leggere lo stato della cura.');
      }
    } finally {
      setLoading(false);
    }
  }, [profileId]);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const compile = useCallback(async () => {
    if (!profileId || busy) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const res = await api.agentCompile(profileId);
      setNotice(
        `Home compilata (${res?.righe?.length ?? 0} righe in ${Math.round(Number(res?.durataMs) || 0)} ms).`
      );
      await refresh();
      return res;
    } catch (err: any) {
      setError(err?.message || 'Compilazione della cura fallita.');
    } finally {
      setBusy(false);
    }
  }, [profileId, busy, refresh]);

  return {
    available,
    checked,
    loading,
    busy,
    error,
    notice,
    state,
    rows,
    cure,
    refresh,
    compile,
  };
}
