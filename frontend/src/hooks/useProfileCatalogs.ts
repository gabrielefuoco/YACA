'use client';
import { useState, useEffect, useCallback, useRef } from 'react';
import { api } from '@/lib/api';
import {
  CatalogoEsploraVoce,
  CataloghiEsploraResponse,
  ProfileTipo,
  ProfiloAnagrafica,
} from '@/types';

interface UseProfileCatalogsOptions {
  onConfigChanged?: (configVersion: string) => void;
  onProfilesChanged?: (profili: ProfiloAnagrafica[], attivo: string) => void;
}

export function useProfileCatalogs({
  onConfigChanged,
  onProfilesChanged,
}: UseProfileCatalogsOptions = {}) {
  const [profili, setProfili] = useState<ProfiloAnagrafica[]>([]);
  const [activeProfileId, setActiveProfileId] = useState<string>('');
  const [selectedProfileId, setSelectedProfileId] = useState<string>('');
  const [isSwitchingProfile, setIsSwitchingProfile] = useState(false);
  const [isMutatingProfile, setIsMutatingProfile] = useState(false);
  const [propagationMessage, setPropagationMessage] = useState<string | null>(null);
  const [cataloghiData, setCataloghiData] = useState<CataloghiEsploraResponse | null>(null);
  const [cataloghiLoading, setCataloghiLoading] = useState(false);

  const selectedProfileIdRef = useRef<string>(selectedProfileId);
  useEffect(() => {
    selectedProfileIdRef.current = selectedProfileId;
  }, [selectedProfileId]);

  const fetchCataloghi = useCallback(
    async (profileId?: string, opzioni?: { silenzioso?: boolean }) => {
      const targetId = profileId || selectedProfileIdRef.current;
      if (!targetId) return;
      try {
        if (!opzioni?.silenzioso) setCataloghiLoading(true);
        const data = await api.getCataloghi(targetId);
        if (data) {
          setCataloghiData(data);
        }
      } catch (err) {
        console.warn('[useProfileCatalogs] Errore caricamento cataloghi:', err);
      } finally {
        if (!opzioni?.silenzioso) setCataloghiLoading(false);
      }
    },
    []
  );

  const fetchProfili = useCallback(async () => {
    try {
      const data = await api.getProfili();
      if (data && Array.isArray(data.profili)) {
        setProfili(data.profili);
        const attivo = typeof data.attivo === 'string' && data.attivo
          ? data.attivo
          : (data.profili.find((p: ProfiloAnagrafica) => p.attivo)?.id || data.profili[0]?.id || '');
        if (attivo) {
          setActiveProfileId(attivo);
        }
        onProfilesChanged?.(data.profili, attivo);
        return { profili: data.profili as ProfiloAnagrafica[], attivo };
      }
    } catch (err) {
      console.warn('[useProfileCatalogs] Errore caricamento profili:', err);
    }
    return null;
  }, [onProfilesChanged]);

  // Inizializzazione: carica i profili e i cataloghi del profilo attivo
  useEffect(() => {
    let isMounted = true;
    (async () => {
      const res = await fetchProfili();
      if (!isMounted || !res?.attivo) return;
      setSelectedProfileId(res.attivo);
      await fetchCataloghi(res.attivo);
    })();
    return () => {
      isMounted = false;
    };
  }, [fetchProfili, fetchCataloghi]);

  const applyServerMutation = useCallback(
    (res: any, preferSelectedId?: string) => {
      if (res?.configVersion && onConfigChanged) {
        onConfigChanged(String(res.configVersion));
      }
      const nextProfili: ProfiloAnagrafica[] = Array.isArray(res?.profili)
        ? res.profili.map((p: any) => ({
            ...p,
            id: String(p.id),
            attivo: String(p.id) === String(res.attivo),
          }))
        : [];
      const nextAttivo = typeof res?.attivo === 'string' ? res.attivo : activeProfileId;
      if (nextProfili.length > 0) {
        setProfili(nextProfili);
        setActiveProfileId(nextAttivo);
        onProfilesChanged?.(nextProfili, nextAttivo);
      }
      const targetSelected =
        preferSelectedId && nextProfili.some((p) => p.id === preferSelectedId)
          ? preferSelectedId
          : nextProfili.some((p) => p.id === selectedProfileIdRef.current)
          ? selectedProfileIdRef.current
          : nextAttivo;
      if (targetSelected) {
        setSelectedProfileId(targetSelected);
      }
      return { nextProfili, nextAttivo, targetSelected };
    },
    [activeProfileId, onConfigChanged, onProfilesChanged]
  );

  // Selezione del profilo da visualizzare/configurare nella dashboard
  const selectProfileTab = useCallback(
    (profileId: string) => {
      setSelectedProfileId(profileId);
      fetchCataloghi(profileId);
    },
    [fetchCataloghi]
  );

  // Cambio profilo attivo su Stremio
  const activateProfile = useCallback(
    async (profileId: string) => {
      if (!profileId || profileId === activeProfileId || isSwitchingProfile) return;
      setIsSwitchingProfile(true);
      try {
        const res = await api.attivaProfilo(profileId);
        applyServerMutation(res, profileId);
        setPropagationMessage(
          "Profilo attivato. I cataloghi su Stremio si aggiorneranno alla prossima apertura dell'app; se Stremio è già aperta, ricarica la pagina o riavviala."
        );
        await fetchCataloghi(profileId);
        return res;
      } catch (err) {
        console.error('[useProfileCatalogs] Errore attivazione profilo:', err);
        throw err;
      } finally {
        setIsSwitchingProfile(false);
      }
    },
    [activeProfileId, isSwitchingProfile, applyServerMutation, fetchCataloghi]
  );

  const createProfile = useCallback(
    async (payload: { nome: string; emoji?: string; tipo: ProfileTipo }) => {
      setIsMutatingProfile(true);
      try {
        const res = await api.creaProfilo(payload);
        const createdId = res?.profilo?.id ? String(res.profilo.id) : undefined;
        applyServerMutation(res, createdId);
        if (createdId) {
          await fetchCataloghi(createdId);
        }
        return res;
      } catch (err) {
        console.error('[useProfileCatalogs] Errore creazione profilo:', err);
        throw err;
      } finally {
        setIsMutatingProfile(false);
      }
    },
    [applyServerMutation, fetchCataloghi]
  );

  const updateProfileAnagrafica = useCallback(
    async (
      profileId: string,
      payload: { nome?: string; emoji?: string; tipo?: ProfileTipo }
    ) => {
      setIsMutatingProfile(true);
      try {
        const res = await api.aggiornaProfilo(profileId, payload);
        applyServerMutation(res, profileId);
        if (payload.tipo !== undefined) {
          await fetchCataloghi(profileId);
        }
        return res;
      } catch (err) {
        console.error('[useProfileCatalogs] Errore aggiornamento profilo:', err);
        throw err;
      } finally {
        setIsMutatingProfile(false);
      }
    },
    [applyServerMutation, fetchCataloghi]
  );

  const deleteProfile = useCallback(
    async (profileId: string) => {
      setIsMutatingProfile(true);
      try {
        const res = await api.eliminaProfilo(profileId);
        const { targetSelected } = applyServerMutation(res);
        if (targetSelected) {
          await fetchCataloghi(targetSelected);
        }
        return res;
      } catch (err) {
        console.error('[useProfileCatalogs] Errore eliminazione profilo:', err);
        throw err;
      } finally {
        setIsMutatingProfile(false);
      }
    },
    [applyServerMutation, fetchCataloghi]
  );

  // Toggle catalogo per il profilo selezionato
  const toggleCatalogActive = useCallback(
    async (id: string, attivo: boolean, profileIdOverride?: string) => {
      const targetId = profileIdOverride || selectedProfileIdRef.current;
      setCataloghiData((prev) => {
        if (!prev) return prev;
        const aggiornaLista = (lista?: CatalogoEsploraVoce[]) =>
          lista ? lista.map((item) => (item.id === id ? { ...item, attivo } : item)) : undefined;
        return {
          ...prev,
          gruppi: {
            suggerimenti: aggiornaLista(prev.gruppi?.suggerimenti),
            watchlist: aggiornaLista(prev.gruppi?.watchlist),
            creazioni: aggiornaLista(prev.gruppi?.creazioni),
            tutti: aggiornaLista(prev.gruppi?.tutti),
          },
        };
      });

      try {
        const res = await api.attivaCatalogo(id, attivo, targetId);
        if (res?.configVersion && onConfigChanged) {
          onConfigChanged(res.configVersion);
        }
        await fetchCataloghi(targetId, { silenzioso: true });
        return res;
      } catch (err) {
        console.error('[useProfileCatalogs] Errore attivazione catalogo:', err);
        await fetchCataloghi(targetId, { silenzioso: true });
        throw err;
      }
    },
    [onConfigChanged, fetchCataloghi]
  );

  // Riordino cataloghi attivi per il profilo selezionato
  const reorderActiveCatalogs = useCallback(
    async (newIds: string[], profileIdOverride?: string) => {
      const targetId = profileIdOverride || selectedProfileIdRef.current;
      setCataloghiData((prev) => {
        if (!prev?.gruppi) return prev;
        const orderMap = new Map(newIds.map((id, idx) => [id, idx]));
        const updateOrder = (list?: CatalogoEsploraVoce[]) =>
          list
            ? list.map((c) => (orderMap.has(c.id) ? { ...c, ordine: orderMap.get(c.id)! } : c))
            : undefined;
        return {
          ...prev,
          gruppi: {
            suggerimenti: updateOrder(prev.gruppi?.suggerimenti),
            watchlist: updateOrder(prev.gruppi?.watchlist),
            creazioni: updateOrder(prev.gruppi?.creazioni),
            tutti: updateOrder(prev.gruppi?.tutti),
          },
        };
      });

      try {
        const res = await api.riordinaCataloghi(newIds, targetId);
        if (res?.configVersion && onConfigChanged) {
          onConfigChanged(res.configVersion);
        }
        await fetchCataloghi(targetId, { silenzioso: true });
        return res;
      } catch (err) {
        console.error('[useProfileCatalogs] Errore riordino cataloghi:', err);
        await fetchCataloghi(targetId, { silenzioso: true });
        throw err;
      }
    },
    [onConfigChanged, fetchCataloghi]
  );

  return {
    profili,
    activeProfileId,
    selectedProfileId,
    setSelectedProfileId,
    selectProfileTab,
    isSwitchingProfile,
    isMutatingProfile,
    propagationMessage,
    cataloghiData,
    cataloghiLoading,
    activateProfile,
    createProfile,
    updateProfileAnagrafica,
    deleteProfile,
    toggleCatalogActive,
    reorderActiveCatalogs,
    fetchCataloghi,
    fetchProfili,
  };
}
