'use client';
import { useState, useRef, useEffect } from 'react';
import {
  Profile,
  ProfileTipo,
  ProfiloAnagrafica,
  Catalog,
  MyList,
  CatalogoEsploraVoce,
  CataloghiEsploraResponse,
  Preset,
} from '@/types';
import { AppTab } from '@/components/layout/TabNav';
import { api } from '@/lib/api';
import { useCura } from '@/hooks/useCura';
import { CreatorPanel } from '@/components/dashboard/CreatorPanel';
import { UserLibraryPanel } from '@/components/dashboard/UserLibraryPanel';
import { ActiveCatalogsPanel } from '@/components/dashboard/ActiveCatalogsPanel';
import { ExplorePanel } from '@/components/dashboard/ExplorePanel';
import { CuraPanel } from '@/components/dashboard/CuraPanel';
import { CatalogLivePreview } from '@/components/dashboard/CatalogLivePreview';
import { EditCatalogModal } from '@/components/modals/EditCatalogModal';
import { Slider } from '@/components/ui/slider';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
  DialogFooter,
} from '@/components/ui/dialog';
import {
  Compass,
  Sparkles,
  Layers,
  Sliders,
  Plus,
  Pencil,
  Trash2,
  AlertTriangle,
  Wand2,
} from 'lucide-react';

interface DashboardPageProps {
  profiles: Profile[];
  editingProfileId: string;
  activeProfileId: string;
  presets?: Preset[];
  customCatalogs?: Catalog[];
  onTogglePreset?: (profileId: string, presetId: string) => void;
  onReorderCatalogs?: (profileId: string, catalogs: Catalog[]) => void;
  onRemoveCatalog?: (profileId: string, catalogId: string) => void;
  onAddCatalog: (profileId: string, catalog: Catalog) => void;
  onUpdateCatalog: (profileId: string, catalog: Catalog) => void;
  onSaveMyList?: (list: MyList) => void;
  onRemoveMyList?: (id: string) => void;
  onUpdateProfile: (id: string, updates: Partial<Profile>) => void;
  syncStatus: any;
  userId?: string;
  onConfigChanged?: (configVersion: string) => void;
  // Shared profile & catalog state from useProfileCatalogs
  cataloghiData: CataloghiEsploraResponse | null;
  cataloghiLoading?: boolean;
  profiliAnagrafica: ProfiloAnagrafica[];
  selectedProfileId?: string;
  onSelectProfileTab?: (profileId: string) => void;
  isSwitchingProfile: boolean;
  isMutatingProfile?: boolean;
  propagationMessage: string | null;
  onActivateProfile: (profileId: string) => Promise<any>;
  onCreateProfile: (payload: { nome: string; emoji?: string; tipo: ProfileTipo }) => Promise<any>;
  onUpdateProfileAnagrafica: (
    profileId: string,
    payload: { nome?: string; emoji?: string; tipo?: ProfileTipo }
  ) => Promise<any>;
  onDeleteProfile: (profileId: string) => Promise<any>;
  onToggleCatalogActive?: (id: string, attivo: boolean, profileId?: string) => Promise<any> | void;
  onReorderActiveCatalogs: (newIds: string[], profileId?: string) => Promise<any>;
  activeTab: AppTab;
  onTabChange: (tab: AppTab) => void;
}

const TIPO_META: Record<ProfileTipo, { label: string; emoji: string; description: string }> = {
  generale: {
    label: 'Generale',
    emoji: '🏠',
    description: 'Tutti i contenuti (film, serie TV e anime).',
  },
  anime: {
    label: 'Anime',
    emoji: '🏮',
    description: 'Solo anime (film e serie anime).',
  },
  bambini: {
    label: 'Bambini',
    emoji: '🧸',
    description: 'Solo contenuti adatti a bambini e famiglie (isola anche i semi).',
  },
};

const QUICK_EMOJIS = ['🏠', '👤', '👨', '👩', '🧒', '🎬', '🍿', '🏮', '🧸', '🌟'];

export function DashboardPage({
  profiles,
  activeProfileId,
  presets,
  onAddCatalog,
  onUpdateCatalog,
  onSaveMyList,
  onUpdateProfile,
  userId,
  onConfigChanged,
  cataloghiData,
  cataloghiLoading,
  profiliAnagrafica,
  selectedProfileId: propsSelectedProfileId,
  onSelectProfileTab,
  isSwitchingProfile,
  isMutatingProfile = false,
  propagationMessage,
  onActivateProfile,
  onCreateProfile,
  onUpdateProfileAnagrafica,
  onDeleteProfile,
  onToggleCatalogActive,
  onReorderActiveCatalogs,
  activeTab,
  onTabChange,
}: DashboardPageProps) {
  // Elenco profili-persona (priorità ai dati anagrafici dal backend `/api/profilo/profili`)
  const listaProfili: ProfiloAnagrafica[] =
    profiliAnagrafica.length > 0
      ? profiliAnagrafica
      : profiles.map((p) => ({
          id: p.id,
          name: p.name,
          emoji: p.emoji,
          tipo: p.tipo || 'generale',
          sliders: p.sliders,
          settings: p.settings,
          attivo: p.id === activeProfileId,
        }));

  const [selectedProfileId, setSelectedProfileId] = useState<string>(
    propsSelectedProfileId || activeProfileId || listaProfili[0]?.id || ''
  );

  useEffect(() => {
    if (propsSelectedProfileId) {
      setSelectedProfileId(propsSelectedProfileId);
    }
  }, [propsSelectedProfileId]);

  useEffect(() => {
    if (!selectedProfileId && activeProfileId) {
      setSelectedProfileId(activeProfileId);
    } else if (
      selectedProfileId &&
      listaProfili.length > 0 &&
      !listaProfili.some((p) => p.id === selectedProfileId)
    ) {
      setSelectedProfileId(activeProfileId || listaProfili[0].id);
    }
  }, [activeProfileId, listaProfili, selectedProfileId]);

  const currentProfilo =
    listaProfili.find((p) => p.id === selectedProfileId) ||
    listaProfili.find((p) => p.id === activeProfileId) ||
    listaProfili[0];
  const currentId = currentProfilo?.id || activeProfileId || '';
  const currentTipo: ProfileTipo = currentProfilo?.tipo || 'generale';
  const currentTipoMeta = TIPO_META[currentTipo] || TIPO_META.generale;
  const isCurrentAttivo = Boolean(currentProfilo?.attivo || currentId === activeProfileId);

  const targetProfile =
    profiles.find((p) => p.id === currentId) ||
    profiles.find((p) => p.id === activeProfileId) ||
    profiles[0];

  // API dell'agente (/api/agent/v1): se AGENT_API è spento risponde 404 e la scheda Cura sparisce.
  const cura = useCura(currentId || undefined);

  useEffect(() => {
    if (activeTab === 'cura' && cura.checked && !cura.available) {
      onTabChange('dashboard');
    }
  }, [activeTab, cura.checked, cura.available, onTabChange]);

  // Cursori (Tonalità e Notorietà)
  const initialSliders =
    targetProfile?.settings?.sliders || targetProfile?.sliders || { tonalita: 0, notorieta: 0 };
  const [tonalita, setTonalita] = useState<number>(
    initialSliders.tonalita ?? initialSliders.cozy ?? 0
  );
  const [notorieta, setNotorieta] = useState<number>(
    initialSliders.notorieta ?? initialSliders.canone ?? 0
  );
  const sliderTimerRef = useRef<NodeJS.Timeout | null>(null);

  // Modale modifica catalogo personalizzato
  const [editingCatalog, setEditingCatalog] = useState<Catalog | null>(null);
  const [isEditOpen, setIsEditOpen] = useState(false);

  // Modali gestione profili (Crea / Modifica / Elimina)
  const [isCreateOpen, setIsCreateOpen] = useState(false);
  const [createNome, setCreateNome] = useState('');
  const [createEmoji, setCreateEmoji] = useState('👤');
  const [createTipo, setCreateTipo] = useState<ProfileTipo>('generale');
  const [createError, setCreateError] = useState<string | null>(null);

  const [isEditProfileOpen, setIsEditProfileOpen] = useState(false);
  const [editNome, setEditNome] = useState('');
  const [editEmoji, setEditEmoji] = useState('');
  const [editTipo, setEditTipo] = useState<ProfileTipo>('generale');
  const [editError, setEditError] = useState<string | null>(null);

  const [isDeleteOpen, setIsDeleteOpen] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);

  const handleEditCatalog = (catalog: any) => {
    if (catalog.source === 'preset' || catalog.fonte === 'preset') return;
    setEditingCatalog({ ...catalog });
    setIsEditOpen(true);
  };

  // Debounced auto-save per i cursori Tonalità e Notorietà
  const handleSliderChange = (newTonalita: number, newNotorieta: number) => {
    setTonalita(newTonalita);
    setNotorieta(newNotorieta);

    if (sliderTimerRef.current) clearTimeout(sliderTimerRef.current);
    sliderTimerRef.current = setTimeout(async () => {
      try {
        const res = await api.configure({
          sliders: { tonalita: newTonalita, notorieta: newNotorieta },
        });
        if (res?.configVersion && onConfigChanged) {
          onConfigChanged(res.configVersion);
        }
      } catch (err) {
        console.warn('[DashboardPage] Errore salvataggio cursori:', err);
      }
    }, 500);
  };

  const openCreateModal = () => {
    setCreateNome('');
    setCreateEmoji('👤');
    setCreateTipo('generale');
    setCreateError(null);
    setIsCreateOpen(true);
  };

  const handleConfirmCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    const nome = createNome.trim();
    if (!nome) {
      setCreateError('Inserisci un nome per il profilo.');
      return;
    }
    setCreateError(null);
    try {
      await onCreateProfile({
        nome,
        emoji: createEmoji.trim() || undefined,
        tipo: createTipo,
      });
      setIsCreateOpen(false);
    } catch (err: any) {
      setCreateError(err?.message || 'Impossibile creare il profilo.');
    }
  };

  const openEditProfileModal = () => {
    if (!currentProfilo) return;
    setEditNome(currentProfilo.name);
    setEditEmoji(currentProfilo.emoji || currentTipoMeta.emoji);
    setEditTipo(currentTipo);
    setEditError(null);
    setIsEditProfileOpen(true);
  };

  const handleConfirmEditProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!currentProfilo) return;
    const nome = editNome.trim();
    if (!nome) {
      setEditError('Il nome del profilo non può essere vuoto.');
      return;
    }
    const payload: { nome?: string; emoji?: string; tipo?: ProfileTipo } = {};
    if (nome !== currentProfilo.name) payload.nome = nome;
    if (editEmoji.trim() !== (currentProfilo.emoji || '')) payload.emoji = editEmoji.trim();
    if (editTipo !== currentTipo) payload.tipo = editTipo;
    if (Object.keys(payload).length === 0) {
      setIsEditProfileOpen(false);
      return;
    }
    setEditError(null);
    try {
      await onUpdateProfileAnagrafica(currentProfilo.id, payload);
      setIsEditProfileOpen(false);
      if (payload.tipo !== undefined) {
        void cura.refresh();
      }
    } catch (err: any) {
      setEditError(err?.message || 'Impossibile aggiornare il profilo.');
    }
  };

  const handleConfirmDeleteProfile = async () => {
    if (!currentProfilo) return;
    setDeleteError(null);
    try {
      await onDeleteProfile(currentProfilo.id);
      setIsDeleteOpen(false);
    } catch (err: any) {
      setDeleteError(err?.message || 'Impossibile eliminare il profilo.');
    }
  };

  // Cataloghi attivi per il profilo selezionato
  const cataloghiAttivi: CatalogoEsploraVoce[] = (() => {
    if (!cataloghiData?.gruppi) return [];
    const tutti: CatalogoEsploraVoce[] = [
      ...(cataloghiData.gruppi.suggerimenti || []),
      ...(cataloghiData.gruppi.watchlist || []),
      ...(cataloghiData.gruppi.creazioni || []),
      ...(cataloghiData.gruppi.tutti || []),
    ];
    const seen = new Set<string>();
    const uniqueAttivi: CatalogoEsploraVoce[] = [];
    for (const c of tutti) {
      if (c.attivo && !seen.has(c.id)) {
        seen.add(c.id);
        uniqueAttivi.push(c);
      }
    }
    return uniqueAttivi.sort((a, b) => (a.ordine ?? 999) - (b.ordine ?? 999));
  })();

  // Scaffali di suggerimento (usati per anteprima live)
  const suggerimentiScaffali = cataloghiData?.gruppi?.suggerimenti || [];
  const previewCatalog = suggerimentiScaffali[0] || cataloghiAttivi[0] || null;
  const previewCatalogId = previewCatalog?.id || null;
  const previewMediaType =
    previewCatalog?.stremioType === 'series' ||
    (!previewCatalog?.stremioType && previewCatalog?.media === 'series')
      ? 'series'
      : 'movie';

  const onlyItaEnabled = Boolean(targetProfile?.settings?.onlyIta);

  const handleOnlyItaToggle = (checked: boolean) => {
    if (!targetProfile) return;
    onUpdateProfile(targetProfile.id, {
      settings: {
        ...(targetProfile.settings || {}),
        onlyIta: checked,
      },
    });
  };

  const canDeleteCurrent = listaProfili.length > 1;
  const isDashboardArea = activeTab === 'dashboard' || activeTab === 'explore' || activeTab === 'cura';

  return (
    <div className="flex flex-col w-full gap-6 sm:gap-8 min-w-0">
      {/* ═══════════════════════════════════════════════════════════════════ */}
      {/* PROFILI-PERSONA & DASHBOARD (Cataloghi attivi / Esplora / Cura)     */}
      {/* ═══════════════════════════════════════════════════════════════════ */}
      {isDashboardArea && (
        <>
          <section className="space-y-3">
            <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-2">
              <div className="flex flex-col gap-1">
                <h2 className="text-xl sm:text-2xl font-black text-marrow-deep tracking-tight">Profili</h2>
                <p className="text-xs sm:text-sm text-marrow-light font-medium">
                  Ogni profilo è una persona del tuo account, con gusti, cataloghi e tipo propri. Solo il profilo attivo viene servito su Stremio.
                </p>
              </div>
              <Button
                type="button"
                size="sm"
                onClick={openCreateModal}
                disabled={isMutatingProfile}
                className="rounded-xl bg-primary text-white hover:bg-primary/90 font-black gap-1.5 self-start sm:self-auto shrink-0 shadow-sm"
              >
                <Plus className="h-4 w-4" />
                Nuovo profilo
              </Button>
            </div>

            <div className="flex overflow-x-auto no-scrollbar gap-2.5 sm:gap-3 pb-2 sm:pb-0 sm:flex-wrap">
              {listaProfili.map((prof) => {
                const isAttivo = Boolean(prof.attivo || prof.id === activeProfileId);
                const isSelected = currentId === prof.id;
                const tipoMeta = TIPO_META[prof.tipo] || TIPO_META.generale;
                const emoji = prof.emoji || tipoMeta.emoji;

                return (
                  <button
                    key={prof.id}
                    type="button"
                    onClick={() => {
                      if (isSwitchingProfile) return;
                      setSelectedProfileId(prof.id);
                      onSelectProfileTab?.(prof.id);
                    }}
                    className={`relative flex flex-col items-center justify-center p-3 sm:p-4 rounded-2xl border transition-all text-center touch-manipulation min-h-[104px] shrink-0 w-[140px] sm:w-[155px] ${
                      isAttivo
                        ? isSelected
                          ? 'border-primary bg-primary text-white shadow-lg shadow-primary/30 scale-[1.02]'
                          : 'border-primary/80 bg-primary/90 text-white shadow-md'
                        : isSelected
                        ? 'border-marrow-light/20 bg-primary/10 text-marrow-deep shadow-lg scale-[1.02]'
                        : 'border-marrow-light/15 bg-white/40 hover:bg-white/70 text-marrow-deep hover:border-primary/40'
                    } ${isSwitchingProfile ? 'opacity-50 cursor-wait' : 'cursor-pointer'}`}
                  >
                    <div className="flex flex-col items-center select-none w-full">
                      <span className="text-2xl sm:text-3xl mb-1">{emoji}</span>
                      <span
                        className={`text-xs sm:text-sm font-black tracking-tight truncate w-full ${
                          isAttivo ? 'text-white' : 'text-marrow-deep'
                        }`}
                      >
                        {prof.name}
                      </span>
                      <span
                        className={`mt-1 px-2 py-0.5 rounded-full text-[10px] font-bold uppercase tracking-wider ${
                          isAttivo
                            ? 'bg-white/20 text-white'
                            : 'bg-primary/10 text-primary'
                        }`}
                      >
                        {tipoMeta.label}
                      </span>
                    </div>

                    {isAttivo && (
                      <span className="absolute top-2 right-2 flex h-2 w-2">
                        <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-white opacity-75" />
                        <span className="relative inline-flex rounded-full h-2 w-2 bg-white" />
                      </span>
                    )}
                  </button>
                );
              })}
            </div>

            {propagationMessage && (
              <p className="text-xs text-emerald-800 bg-emerald-500/10 border border-emerald-500/25 rounded-xl px-3.5 py-2 font-medium">
                {propagationMessage}
              </p>
            )}
          </section>

          {/* Pannello del profilo selezionato */}
          {currentProfilo && (
            <section className="glass-panel p-4 sm:p-6 bg-white/40 rounded-2xl border border-marrow-light/10 space-y-6">
              {/* Header del pannello profilo */}
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-4 border-b border-marrow-light/10">
                <div className="flex items-center gap-3 min-w-0">
                  <div className="size-11 sm:size-12 rounded-2xl flex items-center justify-center bg-white shadow-inner text-2xl sm:text-3xl shrink-0">
                    {currentProfilo.emoji || currentTipoMeta.emoji}
                  </div>
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <h3 className="text-lg sm:text-xl font-black text-marrow-deep tracking-tight truncate">
                        {currentProfilo.name}
                      </h3>
                      <span className="inline-flex items-center px-2 py-0.5 rounded-full text-[10px] font-black uppercase tracking-wider bg-primary/10 text-primary border border-primary/15 shrink-0">
                        {currentTipoMeta.label}
                      </span>
                      {isCurrentAttivo && (
                        <span className="inline-flex items-center px-2 py-0.5 rounded-full text-[10px] font-black uppercase tracking-wider bg-emerald-500/15 text-emerald-800 border border-emerald-500/30 shrink-0">
                          In uso
                        </span>
                      )}
                    </div>
                    <p className="text-xs text-marrow-light font-medium mt-0.5">
                      {currentTipoMeta.description}
                    </p>
                    {!isCurrentAttivo && (
                      <p className="text-xs text-marrow-light font-medium mt-1">
                        Le modifiche sono salvate per questo profilo e raggiungeranno Stremio quando verrà attivato.
                      </p>
                    )}
                  </div>
                </div>

                {/* Azioni del profilo: Modifica, Elimina, Attiva */}
                <div className="flex flex-wrap items-center gap-2 self-start sm:self-center shrink-0">
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={openEditProfileModal}
                    disabled={isMutatingProfile}
                    className="rounded-xl border-marrow-light/20 bg-white/70 hover:bg-white text-marrow-deep font-bold gap-1.5"
                    title="Rinomina o cambia tipo"
                  >
                    <Pencil className="h-3.5 w-3.5" />
                    Modifica
                  </Button>

                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={() => {
                      setDeleteError(null);
                      setIsDeleteOpen(true);
                    }}
                    disabled={!canDeleteCurrent || isMutatingProfile}
                    className="rounded-xl border-destructive/25 bg-white/70 hover:bg-destructive/10 text-destructive font-bold gap-1.5 disabled:opacity-40"
                    title={
                      canDeleteCurrent
                        ? 'Elimina questo profilo'
                        : "L'ultimo profilo dell'account non può essere eliminato"
                    }
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                    Elimina
                  </Button>

                  {isCurrentAttivo ? (
                    <div
                      className="inline-flex items-center justify-center gap-1.5 min-w-[32px] min-h-[32px] px-3 py-1.5 rounded-xl bg-emerald-500/15 text-emerald-800 border border-emerald-500/30 font-bold select-none shadow-sm"
                      title="Profilo attualmente attivo su Stremio"
                    >
                      <svg
                        viewBox="0 0 24 24"
                        className="w-4 h-4 shrink-0 text-emerald-600"
                        fill="none"
                        stroke="currentColor"
                        strokeWidth="2.5"
                        strokeLinecap="round"
                        strokeLinejoin="round"
                        aria-hidden="true"
                      >
                        <path d="M18.36 6.64a9 9 0 1 1-12.73 0" />
                        <line x1="12" y1="2" x2="12" y2="12" />
                      </svg>
                      <span className="text-xs font-black uppercase tracking-wider">Attivo</span>
                    </div>
                  ) : (
                    <button
                      type="button"
                      onClick={() => void onActivateProfile(currentProfilo.id)}
                      disabled={isSwitchingProfile}
                      className="inline-flex items-center justify-center gap-1.5 min-w-[32px] min-h-[32px] px-3.5 py-1.5 rounded-xl bg-primary text-white hover:bg-primary/90 active:scale-95 border border-primary/20 shadow-sm transition-all disabled:opacity-50 disabled:pointer-events-none touch-manipulation cursor-pointer"
                      title={`Attiva profilo ${currentProfilo.name}`}
                      aria-label={`Attiva profilo ${currentProfilo.name}`}
                    >
                      <svg
                        viewBox="0 0 24 24"
                        className="w-4 h-4 shrink-0"
                        fill="none"
                        stroke="currentColor"
                        strokeWidth="2.5"
                        strokeLinecap="round"
                        strokeLinejoin="round"
                        aria-hidden="true"
                      >
                        <path d="M18.36 6.64a9 9 0 1 1-12.73 0" />
                        <line x1="12" y1="2" x2="12" y2="12" />
                      </svg>
                      <span className="text-xs font-black uppercase tracking-wider">Attiva</span>
                    </button>
                  )}
                </div>
              </div>

              {/* Cursori Raccomandazione */}
              <div className="space-y-3 p-3.5 sm:p-4 rounded-xl bg-white/40 border border-marrow-light/10">
                <div className="flex items-center gap-1.5">
                  <Sliders className="h-4 w-4 text-primary" />
                  <span className="text-xs font-black uppercase tracking-wider text-marrow-deep">
                    Cursori Raccomandazione
                  </span>
                </div>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4 pt-1">
                  {/* Tonalità */}
                  <div className="space-y-1.5">
                    <div className="flex justify-between items-center text-xs">
                      <span className="font-bold text-marrow-deep">Tonalità</span>
                      <span className="font-bold text-primary">
                        {tonalita < -0.2
                          ? 'Cupa / Intensa'
                          : tonalita > 0.2
                          ? 'Leggera / Cozy'
                          : 'Bilanciata'}{' '}
                        ({tonalita.toFixed(1)})
                      </span>
                    </div>
                    <Slider
                      value={[tonalita]}
                      min={-1}
                      max={1}
                      step={0.1}
                      onValueChange={([val]) => handleSliderChange(val, notorieta)}
                    />
                    <div className="flex justify-between text-[10px] text-marrow-light/70 font-semibold px-0.5">
                      <span>Cupa / Tesa</span>
                      <span>Equilibrata</span>
                      <span>Leggera / Cozy</span>
                    </div>
                  </div>

                  {/* Notorietà */}
                  <div className="space-y-1.5">
                    <div className="flex justify-between items-center text-xs">
                      <span className="font-bold text-marrow-deep">Notorietà</span>
                      <span className="font-bold text-primary">
                        {notorieta < -0.2
                          ? 'Di nicchia / Raro'
                          : notorieta > 0.2
                          ? 'Mainstream / Popolare'
                          : 'Bilanciata'}{' '}
                        ({notorieta.toFixed(1)})
                      </span>
                    </div>
                    <Slider
                      value={[notorieta]}
                      min={-1}
                      max={1}
                      step={0.1}
                      onValueChange={([val]) => handleSliderChange(tonalita, val)}
                    />
                    <div className="flex justify-between text-[10px] text-marrow-light/70 font-semibold px-0.5">
                      <span>Di nicchia / Cult</span>
                      <span>Equilibrata</span>
                      <span>Popolari / Mainstream</span>
                    </div>
                  </div>
                </div>
              </div>

              {/* Filtro lingua italiana per il profilo */}
              <div className="space-y-2 p-3.5 sm:p-4 rounded-xl bg-white/40 border border-marrow-light/10">
                <label
                  htmlFor="only-ita-toggle"
                  className="flex items-start gap-2.5 cursor-pointer select-none"
                >
                  <input
                    id="only-ita-toggle"
                    type="checkbox"
                    checked={onlyItaEnabled}
                    onChange={(e) => handleOnlyItaToggle(e.target.checked)}
                    className="mt-0.5 h-4 w-4 rounded border-marrow-light/40 text-primary focus:ring-primary accent-primary shrink-0"
                  />
                  <div className="space-y-0.5 min-w-0">
                    <span className="block text-xs font-black uppercase tracking-wider text-marrow-deep">
                      Solo contenuti in italiano
                    </span>
                    <span className="block text-xs text-marrow-light font-medium">
                      Filtra i cataloghi sui titoli disponibili in italiano; vale per i cataloghi, non per le righe suggerite.
                    </span>
                  </div>
                </label>

                <details className="pl-6 text-xs text-marrow-light">
                  <summary className="cursor-pointer font-bold text-amber-800 hover:underline select-none">
                    {onlyItaEnabled
                      ? 'Attenzione: alcuni cataloghi scendono sotto i 20 titoli (dettagli)'
                      : 'Nota su copertura e cataloghi con pochi titoli'}
                  </summary>
                  <div className="mt-2 space-y-1.5 rounded-lg bg-amber-50/70 border border-amber-200/80 p-2.5 text-marrow-deep">
                    <p className="font-semibold">
                      Con il filtro attivo alcuni cataloghi scendono sotto una pagina (20 titoli):
                    </p>
                    <ul className="list-disc pl-4 space-y-0.5 text-[11px]">
                      <li>
                        <strong>K-drama: romantici</strong> — 9 su 222
                      </li>
                      <li>
                        <strong>Bollywood &amp; cinema indiano</strong> — 12 su 604
                      </li>
                      <li>
                        <strong>Docuserie</strong> (es. true crime) — 0-1 su 64
                      </li>
                      <li>
                        <strong>Nordic noir</strong> — 28 su 112 (vicino alla soglia)
                      </li>
                    </ul>
                    <p className="text-[11px] text-marrow-light">
                      Vale per i cataloghi, non per le righe suggerite (Hero), la watchlist, la ricerca o gli anime simulcast.
                    </p>
                  </div>
                </details>
              </div>

              {/* Schede del profilo: Cataloghi attivi | Esplora | (Cura se AGENT_API è attivo) */}
              <div className="space-y-4 pt-1">
                <div className="flex items-center justify-center w-full">
                  <div className="flex items-center gap-1.5 p-1.5 bg-white/60 rounded-2xl border border-marrow-light/10 shadow-sm overflow-x-auto no-scrollbar">
                    <button
                      type="button"
                      onClick={() => onTabChange('dashboard')}
                      className={`flex items-center gap-2 px-4 sm:px-6 py-2 rounded-xl text-xs sm:text-sm font-black uppercase tracking-wider transition-all touch-manipulation min-h-[36px] whitespace-nowrap ${
                        activeTab === 'dashboard'
                          ? 'bg-primary text-white shadow-lg shadow-primary/30'
                          : 'text-marrow-deep hover:text-primary hover:bg-white/60'
                      }`}
                    >
                      <Layers className="h-4 w-4" />
                      <span>Cataloghi attivi</span>
                      <span
                        className={`text-xs px-1.5 py-0.5 rounded-full font-bold ${
                          activeTab === 'dashboard'
                            ? 'bg-white/20 text-white'
                            : 'bg-primary/10 text-primary'
                        }`}
                      >
                        {cataloghiAttivi.length}
                      </span>
                    </button>
                    <button
                      type="button"
                      onClick={() => onTabChange('explore')}
                      className={`flex items-center gap-2 px-4 sm:px-6 py-2 rounded-xl text-xs sm:text-sm font-black uppercase tracking-wider transition-all touch-manipulation min-h-[36px] whitespace-nowrap ${
                        activeTab === 'explore'
                          ? 'bg-primary text-white shadow-lg shadow-primary/30'
                          : 'text-marrow-deep hover:text-primary hover:bg-white/60'
                      }`}
                    >
                      <Compass className="h-4 w-4" />
                      <span>Esplora</span>
                    </button>
                    {cura.available && (
                      <button
                        type="button"
                        onClick={() => onTabChange('cura')}
                        className={`flex items-center gap-2 px-4 sm:px-6 py-2 rounded-xl text-xs sm:text-sm font-black uppercase tracking-wider transition-all touch-manipulation min-h-[36px] whitespace-nowrap ${
                          activeTab === 'cura'
                            ? 'bg-primary text-white shadow-lg shadow-primary/30'
                            : 'text-marrow-deep hover:text-primary hover:bg-white/60'
                        }`}
                      >
                        <Wand2 className="h-4 w-4" />
                        <span>Cura</span>
                      </button>
                    )}
                  </div>
                </div>

                {activeTab === 'dashboard' && (
                  <ActiveCatalogsPanel
                    catalogs={cataloghiAttivi}
                    loading={cataloghiLoading}
                    profileId={currentId}
                    onReorder={(ids) => onReorderActiveCatalogs(ids, currentId)}
                    onGoToExplore={() => onTabChange('explore')}
                    onEditCatalog={handleEditCatalog}
                  />
                )}

                {activeTab === 'explore' && (
                  <ExplorePanel
                    data={cataloghiData}
                    loading={cataloghiLoading}
                    profileId={currentId}
                    presets={presets}
                    onToggleActive={(id, attivo) => onToggleCatalogActive?.(id, attivo, currentId)}
                    onEditCatalog={handleEditCatalog}
                    onConfigChanged={onConfigChanged}
                  />
                )}

                {activeTab === 'cura' && cura.available && (
                  <CuraPanel
                    available={cura.available}
                    loading={cura.loading}
                    busy={cura.busy}
                    error={cura.error}
                    notice={cura.notice}
                    state={cura.state}
                    rows={cura.rows}
                    cure={cura.cure}
                    istantanee={cura.istantanee}
                    onRefresh={() => void cura.refresh()}
                    onCompile={cura.compile}
                    onRestoreIstantanea={cura.restoreIstantanea}
                  />
                )}
              </div>
            </section>
          )}
        </>
      )}

      {/* ═══════════════════════════════════════════════════════════════════ */}
      {/* GUSTI (Cursori Raccomandazione a livello di account)                */}
      {/* ═══════════════════════════════════════════════════════════════════ */}
      {activeTab === 'gusti' && (
        <div className="space-y-6 min-w-0">
          <div className="flex flex-col gap-1">
            <div className="flex items-center gap-2">
              <Sliders className="h-6 w-6 text-primary" />
              <h2 className="text-xl sm:text-2xl font-black text-marrow-deep tracking-tight">
                Gusti (Cursori Raccomandazione)
              </h2>
            </div>
            <p className="text-xs sm:text-sm text-marrow-light font-medium">
              Cursori unici per l&apos;account: regolano l&apos;atmosfera e la rarità delle raccomandazioni generate.
            </p>
          </div>

          <div className="space-y-6 glass-panel p-4 sm:p-6 bg-white/40 rounded-2xl border border-marrow-light/10">
            <div className="grid grid-cols-1 md:grid-cols-2 gap-6 pt-1">
              <div className="space-y-2">
                <div className="flex justify-between items-center text-xs">
                  <span className="font-black uppercase tracking-wider text-marrow-deep">Tonalità</span>
                  <span className="font-bold text-primary">
                    {tonalita < -0.2 ? 'Cupa / Intensa' : tonalita > 0.2 ? 'Leggera / Cozy' : 'Bilanciata'} (
                    {tonalita.toFixed(1)})
                  </span>
                </div>
                <Slider
                  value={[tonalita]}
                  min={-1}
                  max={1}
                  step={0.1}
                  onValueChange={([val]) => handleSliderChange(val, notorieta)}
                />
                <div className="flex justify-between text-[11px] text-marrow-light/70 font-semibold px-0.5">
                  <span>Cupa / Tesa</span>
                  <span>Equilibrata</span>
                  <span>Leggera / Cozy</span>
                </div>
              </div>

              <div className="space-y-2">
                <div className="flex justify-between items-center text-xs">
                  <span className="font-black uppercase tracking-wider text-marrow-deep">Notorietà</span>
                  <span className="font-bold text-primary">
                    {notorieta < -0.2 ? 'Di nicchia / Raro' : notorieta > 0.2 ? 'Mainstream / Popolare' : 'Bilanciata'} (
                    {notorieta.toFixed(1)})
                  </span>
                </div>
                <Slider
                  value={[notorieta]}
                  min={-1}
                  max={1}
                  step={0.1}
                  onValueChange={([val]) => handleSliderChange(tonalita, val)}
                />
                <div className="flex justify-between text-[11px] text-marrow-light/70 font-semibold px-0.5">
                  <span>Di nicchia / Cult</span>
                  <span>Equilibrata</span>
                  <span>Popolari / Mainstream</span>
                </div>
              </div>
            </div>

            {previewCatalogId && (
              <div className="pt-2 border-t border-marrow-light/10">
                <div className="flex items-center gap-1.5 mb-2">
                  <Sparkles className="h-3.5 w-3.5 text-primary" />
                  <span className="text-xs font-bold text-marrow-deep uppercase tracking-wider">
                    Anteprima in tempo reale
                  </span>
                </div>
                <div className="rounded-xl border border-marrow-light/10 bg-white/30 p-2 overflow-hidden">
                  <CatalogLivePreview
                    catalogId={previewCatalogId}
                    userId={userId || 'global'}
                    profileId={targetProfile?.id || currentId || 'global'}
                    sliders={{ tonalita, notorieta }}
                    type={previewMediaType}
                  />
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {/* ═══════════════════════════════════════════════════════════════════ */}
      {/* CREATORE DI CATALOGHI                                               */}
      {/* ═══════════════════════════════════════════════════════════════════ */}
      {activeTab === 'creator' && (
        <div className="space-y-6 min-w-0">
          <div className="flex flex-col gap-1">
            <h2 className="text-xl sm:text-2xl font-black text-marrow-deep tracking-tight">
              Creatore di Cataloghi
            </h2>
            <p className="text-xs sm:text-sm text-marrow-light font-medium">
              Crea nuovi cataloghi tematici personalizzati a livello di account.
            </p>
          </div>
          <div className="glass-panel p-3 sm:p-6 bg-white/40 rounded-2xl border border-marrow-light/10">
            <CreatorPanel
              onAddCatalog={(catalog) => {
                onAddCatalog(currentId || activeProfileId, catalog);
                onTabChange('dashboard');
              }}
            />
          </div>
        </div>
      )}

      {/* ═══════════════════════════════════════════════════════════════════ */}
      {/* LIBRERIA UTENTE                                                     */}
      {/* ═══════════════════════════════════════════════════════════════════ */}
      {activeTab === 'library' && (
        <div className="space-y-6 min-w-0">
          <div className="flex flex-col gap-1">
            <h2 className="text-xl sm:text-2xl font-black text-marrow-deep tracking-tight">
              Libreria Utente
            </h2>
            <p className="text-xs sm:text-sm text-marrow-light font-medium">
              La libreria dell&apos;account: titoli salvati e watchlist personale.
            </p>
          </div>
          <div className="glass-panel p-3 sm:p-6 bg-white/40 rounded-2xl border border-marrow-light/10">
            {targetProfile && userId && (
              <UserLibraryPanel
                profileId={targetProfile.id}
                userId={userId}
                profile={targetProfile}
                onUpdateProfile={onUpdateProfile}
                onCreateCatalog={(list) => {
                  if (onSaveMyList) onSaveMyList(list);
                  onTabChange('dashboard');
                }}
              />
            )}
          </div>
        </div>
      )}

      {/* Dialog: Crea nuovo profilo */}
      <Dialog open={isCreateOpen} onOpenChange={setIsCreateOpen}>
        <DialogContent className="max-w-md w-[calc(100vw-2rem)] bg-[#fdfaf5] border border-marrow-light/20 rounded-2xl">
          <DialogHeader className="text-left">
            <DialogTitle className="text-lg font-black text-marrow-deep">
              Nuovo profilo
            </DialogTitle>
            <DialogDescription className="text-xs text-marrow-light">
              Aggiungi una persona al tuo account con nome, emoji e tipo di contenuti.
            </DialogDescription>
          </DialogHeader>
          <form onSubmit={handleConfirmCreate} className="space-y-4">
            <div className="space-y-1.5">
              <Label htmlFor="create-profile-name" className="text-xs font-black uppercase text-marrow-deep">
                Nome
              </Label>
              <Input
                id="create-profile-name"
                value={createNome}
                onChange={(e) => setCreateNome(e.target.value)}
                maxLength={40}
                placeholder="es. Marco, Bambini, Anime..."
                className="bg-white/80 border-marrow-light/20 rounded-xl"
                autoFocus
              />
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="create-profile-emoji" className="text-xs font-black uppercase text-marrow-deep">
                Emoji
              </Label>
              <div className="flex flex-wrap items-center gap-1.5">
                {QUICK_EMOJIS.map((em) => (
                  <button
                    key={em}
                    type="button"
                    onClick={() => setCreateEmoji(em)}
                    className={`w-9 h-9 rounded-xl border text-lg flex items-center justify-center transition-all cursor-pointer ${
                      createEmoji === em
                        ? 'border-primary bg-primary/15 scale-105'
                        : 'border-marrow-light/20 bg-white/70 hover:bg-white'
                    }`}
                  >
                    {em}
                  </button>
                ))}
                <Input
                  id="create-profile-emoji"
                  value={createEmoji}
                  onChange={(e) => setCreateEmoji(e.target.value.slice(0, 8))}
                  className="w-16 h-9 text-center bg-white/80 border-marrow-light/20 rounded-xl"
                />
              </div>
            </div>

            <div className="space-y-1.5">
              <Label className="text-xs font-black uppercase text-marrow-deep">Tipo</Label>
              <div className="grid grid-cols-3 gap-2">
                {(['generale', 'anime', 'bambini'] as ProfileTipo[]).map((t) => (
                  <button
                    key={t}
                    type="button"
                    onClick={() => setCreateTipo(t)}
                    className={`flex flex-col items-center gap-1 p-2.5 rounded-xl border text-xs font-bold transition-all cursor-pointer ${
                      createTipo === t
                        ? 'border-primary bg-primary text-white shadow-sm'
                        : 'border-marrow-light/20 bg-white/70 text-marrow-deep hover:bg-white'
                    }`}
                  >
                    <span className="text-lg">{TIPO_META[t].emoji}</span>
                    <span>{TIPO_META[t].label}</span>
                  </button>
                ))}
              </div>
              <p className="text-[11px] text-marrow-light font-medium">
                {TIPO_META[createTipo].description}
              </p>
            </div>

            {createError && (
              <p className="text-xs font-semibold text-destructive">{createError}</p>
            )}

            <DialogFooter className="gap-2">
              <Button
                type="button"
                variant="outline"
                onClick={() => setIsCreateOpen(false)}
                className="rounded-xl"
              >
                Annulla
              </Button>
              <Button
                type="submit"
                disabled={isMutatingProfile}
                className="rounded-xl bg-primary text-white hover:bg-primary/90 font-black"
              >
                Crea profilo
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      {/* Dialog: Modifica profilo (rinomina / emoji / cambia tipo) */}
      <Dialog open={isEditProfileOpen} onOpenChange={setIsEditProfileOpen}>
        <DialogContent className="max-w-md w-[calc(100vw-2rem)] bg-[#fdfaf5] border border-marrow-light/20 rounded-2xl">
          <DialogHeader className="text-left">
            <DialogTitle className="text-lg font-black text-marrow-deep">
              Modifica profilo
            </DialogTitle>
            <DialogDescription className="text-xs text-marrow-light">
              Aggiorna nome, emoji o tipo di «{currentProfilo?.name}».
            </DialogDescription>
          </DialogHeader>
          <form onSubmit={handleConfirmEditProfile} className="space-y-4">
            <div className="space-y-1.5">
              <Label htmlFor="edit-profile-name" className="text-xs font-black uppercase text-marrow-deep">
                Nome
              </Label>
              <Input
                id="edit-profile-name"
                value={editNome}
                onChange={(e) => setEditNome(e.target.value)}
                maxLength={40}
                className="bg-white/80 border-marrow-light/20 rounded-xl"
              />
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="edit-profile-emoji" className="text-xs font-black uppercase text-marrow-deep">
                Emoji
              </Label>
              <div className="flex flex-wrap items-center gap-1.5">
                {QUICK_EMOJIS.map((em) => (
                  <button
                    key={em}
                    type="button"
                    onClick={() => setEditEmoji(em)}
                    className={`w-9 h-9 rounded-xl border text-lg flex items-center justify-center transition-all cursor-pointer ${
                      editEmoji === em
                        ? 'border-primary bg-primary/15 scale-105'
                        : 'border-marrow-light/20 bg-white/70 hover:bg-white'
                    }`}
                  >
                    {em}
                  </button>
                ))}
                <Input
                  id="edit-profile-emoji"
                  value={editEmoji}
                  onChange={(e) => setEditEmoji(e.target.value.slice(0, 8))}
                  className="w-16 h-9 text-center bg-white/80 border-marrow-light/20 rounded-xl"
                />
              </div>
            </div>

            <div className="space-y-1.5">
              <Label className="text-xs font-black uppercase text-marrow-deep">Tipo</Label>
              <div className="grid grid-cols-3 gap-2">
                {(['generale', 'anime', 'bambini'] as ProfileTipo[]).map((t) => (
                  <button
                    key={t}
                    type="button"
                    onClick={() => setEditTipo(t)}
                    className={`flex flex-col items-center gap-1 p-2.5 rounded-xl border text-xs font-bold transition-all cursor-pointer ${
                      editTipo === t
                        ? 'border-primary bg-primary text-white shadow-sm'
                        : 'border-marrow-light/20 bg-white/70 text-marrow-deep hover:bg-white'
                    }`}
                  >
                    <span className="text-lg">{TIPO_META[t].emoji}</span>
                    <span>{TIPO_META[t].label}</span>
                  </button>
                ))}
              </div>
              {editTipo !== currentTipo && (
                <div className="flex items-start gap-2 rounded-xl bg-amber-50 border border-amber-300 p-2.5 text-amber-900 text-[11px] font-semibold">
                  <AlertTriangle className="h-4 w-4 shrink-0 text-amber-600 mt-0.5" />
                  <span>
                    Cambiare il tipo da <strong>{TIPO_META[currentTipo].label}</strong> a{' '}
                    <strong>{TIPO_META[editTipo].label}</strong> elimina le istantanee curate di questo profilo. Le istruzioni di cura restano.
                  </span>
                </div>
              )}
            </div>

            {editError && (
              <p className="text-xs font-semibold text-destructive">{editError}</p>
            )}

            <DialogFooter className="gap-2">
              <Button
                type="button"
                variant="outline"
                onClick={() => setIsEditProfileOpen(false)}
                className="rounded-xl"
              >
                Annulla
              </Button>
              <Button
                type="submit"
                disabled={isMutatingProfile}
                className="rounded-xl bg-primary text-white hover:bg-primary/90 font-black"
              >
                Salva modifiche
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      {/* Dialog: Conferma eliminazione profilo */}
      <Dialog open={isDeleteOpen} onOpenChange={setIsDeleteOpen}>
        <DialogContent className="max-w-md w-[calc(100vw-2rem)] bg-[#fdfaf5] border border-marrow-light/20 rounded-2xl">
          <DialogHeader className="text-left">
            <DialogTitle className="text-lg font-black text-marrow-deep">
              Elimina profilo «{currentProfilo?.name}»
            </DialogTitle>
            <DialogDescription className="text-xs text-marrow-light">
              Questa azione rimuove il profilo, la sua storia e le sue istantanee curate.
              {isCurrentAttivo
                ? ' Poiché è il profilo attivo, l’attivazione passerà automaticamente al primo profilo rimasto.'
                : ''}
            </DialogDescription>
          </DialogHeader>
          {deleteError && (
            <p className="text-xs font-semibold text-destructive">{deleteError}</p>
          )}
          <DialogFooter className="gap-2">
            <Button
              type="button"
              variant="outline"
              onClick={() => setIsDeleteOpen(false)}
              className="rounded-xl"
            >
              Annulla
            </Button>
            <Button
              type="button"
              disabled={isMutatingProfile}
              onClick={() => void handleConfirmDeleteProfile()}
              className="rounded-xl bg-destructive text-white hover:bg-destructive/90 font-black"
            >
              Elimina
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* Modale modifica catalogo creato */}
      <EditCatalogModal
        open={isEditOpen}
        onClose={() => {
          setEditingCatalog(null);
          setIsEditOpen(false);
        }}
        catalog={editingCatalog}
        onUpdateCatalog={(cat) => onUpdateCatalog(currentId || activeProfileId, cat)}
      />
    </div>
  );
}
