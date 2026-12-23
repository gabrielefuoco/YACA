'use client';
import { useState } from 'react';
import {
  AgentCuraResponse,
  AgentIstantaneeResponse,
  AgentRowsResponse,
  AgentStateResponse,
  CuraOperazione,
} from '@/types';
import { Button } from '@/components/ui/button';
import {
  Sparkles,
  RefreshCw,
  History,
  RotateCcw,
  ChevronDown,
  ChevronUp,
  CheckCircle2,
  AlertCircle,
  Loader2,
  Wand2,
} from 'lucide-react';

interface CuraPanelProps {
  available: boolean;
  loading: boolean;
  busy: boolean;
  error: string | null;
  notice: string | null;
  state: AgentStateResponse | null;
  rows: AgentRowsResponse | null;
  cure: AgentCuraResponse | null;
  istantanee: AgentIstantaneeResponse | null;
  onRefresh: () => void;
  onCompile: () => Promise<any>;
  onRestoreIstantanea: (id: string) => Promise<any>;
}

function formatDateIt(iso?: string | null): string {
  if (!iso) return '—';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString('it-IT', {
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

function formatOperazione(op: CuraOperazione): string {
  const kind = op.op || 'istruzione';
  const target = op.nome || op.riga || op.rowId || '';
  if (kind === 'crea_riga' || kind === 'nuova_riga') {
    const semiCount = Array.isArray(op.semi) ? op.semi.length : 0;
    return `Crea riga «${target || 'senza nome'}» (${semiCount} semi)`;
  }
  if (kind === 'rinomina') return `Rinomina «${op.riga || op.rowId || ''}» → «${op.nome || ''}»`;
  if (kind === 'rimuovi') return `Rimuovi «${target}»`;
  if (kind === 'stato') return `${op.attiva === false ? 'Spegni' : 'Accendi'} «${target}»`;
  if (kind === 'ordine' && Array.isArray(op.ordine)) {
    return `Riordina ${op.ordine.length} righe`;
  }
  return target ? `${kind}: ${target}` : kind;
}

export function CuraPanel({
  available,
  loading,
  busy,
  error,
  notice,
  state,
  rows,
  cure,
  istantanee,
  onRefresh,
  onCompile,
  onRestoreIstantanea,
}: CuraPanelProps) {
  const [expandedRowId, setExpandedRowId] = useState<string | null>(null);

  if (!available) return null;

  const righeVive = rows?.righe || [];
  const listaOperazioni = cure?.operazioni || [];
  const listaIstantanee = istantanee?.istantanee || [];

  return (
    <div className="space-y-5 min-w-0">
      {/* Header stato cura */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 p-4 rounded-2xl bg-white/50 border border-marrow-light/10">
        <div className="space-y-1 min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <Wand2 className="h-4 w-4 text-primary shrink-0" />
            <h3 className="text-base sm:text-lg font-black text-marrow-deep tracking-tight">
              Cura &amp; Istantanee
            </h3>
            {state && (
              <span className="inline-flex items-center px-2 py-0.5 rounded-full text-[10px] font-black uppercase tracking-wider bg-primary/10 text-primary">
                v{state.cura.versione} · {state.cura.operazioni} istruzioni
              </span>
            )}
            {state && state.segnaliDopo > 0 && (
              <span className="inline-flex items-center px-2 py-0.5 rounded-full text-[10px] font-black uppercase tracking-wider bg-amber-500/15 text-amber-800 border border-amber-500/30">
                +{state.segnaliDopo} segnali nuovi
              </span>
            )}
          </div>
          <p className="text-xs text-marrow-light font-medium">
            {state?.compilata ? (
              <>
                Ultima compilazione: <strong className="text-marrow-deep">{formatDateIt(state.compilata.il)}</strong>
                {' '}({Math.round(state.compilata.durataMs)} ms) —{' '}
                {state.compilata.esito === 'ok' ? (
                  <span className="text-emerald-700 font-bold">riuscita</span>
                ) : (
                  <span className="text-destructive font-bold">
                    errore{state.compilata.errore?.message ? `: ${state.compilata.errore.message}` : ''}
                  </span>
                )}
              </>
            ) : (
              'Nessuna istantanea ancora compilata per questo profilo.'
            )}
          </p>
        </div>

        <div className="flex items-center gap-2 shrink-0">
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={onRefresh}
            disabled={loading || busy}
            className="rounded-xl border-marrow-light/20 bg-white/70 hover:bg-white text-marrow-deep font-bold gap-1.5"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
            Aggiorna
          </Button>
          <Button
            type="button"
            size="sm"
            onClick={() => void onCompile()}
            disabled={busy}
            className="rounded-xl bg-primary text-white hover:bg-primary/90 font-black gap-1.5 shadow-sm"
          >
            {busy ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Sparkles className="h-3.5 w-3.5" />}
            Compila cura
          </Button>
        </div>
      </div>

      {notice && (
        <div className="flex items-center gap-2 px-3.5 py-2.5 rounded-xl bg-emerald-500/10 border border-emerald-500/25 text-emerald-900 text-xs font-semibold">
          <CheckCircle2 className="h-4 w-4 text-emerald-700 shrink-0" />
          <span>{notice}</span>
        </div>
      )}

      {error && (
        <div className="flex items-center gap-2 px-3.5 py-2.5 rounded-xl bg-destructive/10 border border-destructive/25 text-destructive text-xs font-semibold">
          <AlertCircle className="h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {/* Righe dell'istantanea viva */}
      <div className="space-y-2.5">
        <div className="flex items-center justify-between">
          <h4 className="text-xs font-black uppercase tracking-wider text-marrow-deep">
            Righe dell&apos;istantanea viva ({righeVive.length})
          </h4>
        </div>

        {loading && righeVive.length === 0 ? (
          <div className="flex flex-col gap-2">
            {[0, 1, 2].map((i) => (
              <div key={i} className="h-14 rounded-xl border border-marrow-light/10 bg-white/40 animate-pulse" />
            ))}
          </div>
        ) : righeVive.length === 0 ? (
          <div className="rounded-xl border border-dashed border-marrow-light/20 p-6 text-center bg-white/30">
            <p className="text-xs font-semibold text-marrow-light">
              Nessuna istantanea viva per questo profilo. Premi «Compila cura» per generarne una.
            </p>
          </div>
        ) : (
          <div className="flex flex-col gap-2">
            {righeVive.map((riga) => {
              const isExpanded = expandedRowId === riga.rowId;
              return (
                <div
                  key={riga.rowId}
                  className="rounded-xl bg-white/55 border border-marrow-light/15 overflow-hidden"
                >
                  <button
                    type="button"
                    onClick={() => setExpandedRowId(isExpanded ? null : riga.rowId)}
                    className="w-full px-3.5 py-2.5 flex items-center justify-between gap-3 text-left hover:bg-white/70 transition-colors cursor-pointer"
                  >
                    <div className="flex items-center gap-2.5 min-w-0">
                      <span className="text-[11px] font-mono font-bold text-marrow-light/70 w-5 shrink-0">
                        {riga.ordine}.
                      </span>
                      <div className="min-w-0">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <span className="text-xs sm:text-sm font-black text-marrow-deep truncate">
                            {riga.nome || riga.rowId}
                          </span>
                          <span className="px-1.5 py-0.5 rounded bg-primary/10 text-primary text-[10px] font-black uppercase">
                            {riga.origine}
                          </span>
                          <span className="px-1.5 py-0.5 rounded bg-white/80 border border-marrow-light/15 text-marrow-deep text-[10px] font-bold uppercase">
                            {riga.medium === 'series' ? 'Serie' : 'Film'}
                          </span>
                          {riga.stato === 'spenta' && (
                            <span className="px-1.5 py-0.5 rounded bg-amber-500/15 text-amber-800 text-[10px] font-black uppercase">
                              Spenta
                            </span>
                          )}
                        </div>
                        <p className="text-[11px] text-marrow-light font-medium mt-0.5">
                          {riga.titoli.length} titoli · {riga.semi.length} semi
                        </p>
                      </div>
                    </div>
                    {isExpanded ? (
                      <ChevronUp className="h-4 w-4 text-marrow-light shrink-0" />
                    ) : (
                      <ChevronDown className="h-4 w-4 text-marrow-light shrink-0" />
                    )}
                  </button>

                  {isExpanded && riga.titoli.length > 0 && (
                    <div className="px-3.5 pb-3 pt-1 border-t border-marrow-light/10 bg-white/40">
                      <div className="flex flex-wrap gap-1.5 pt-1.5">
                        {riga.titoli.slice(0, 20).map((t, idx) => {
                          const label = String(t.titolo || t.title || t.name || t.tmdbId || t.id || `Titolo ${idx + 1}`);
                          return (
                            <span
                              key={`${riga.rowId}-t-${idx}`}
                              className="px-2 py-0.5 rounded-lg bg-white/80 border border-marrow-light/15 text-[11px] font-semibold text-marrow-deep"
                            >
                              {label}
                              {t.anno ? ` (${t.anno})` : ''}
                            </span>
                          );
                        })}
                        {riga.titoli.length > 20 && (
                          <span className="px-2 py-0.5 rounded-lg text-[11px] font-semibold text-marrow-light">
                            +{riga.titoli.length - 20} altri
                          </span>
                        )}
                      </div>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* Istruzioni di cura */}
      <div className="space-y-2">
        <h4 className="text-xs font-black uppercase tracking-wider text-marrow-deep">
          Istruzioni di cura ({listaOperazioni.length})
        </h4>
        {listaOperazioni.length === 0 ? (
          <p className="text-xs text-marrow-light font-medium rounded-xl bg-white/30 border border-marrow-light/10 px-3.5 py-3">
            Nessuna istruzione salvata: questo profilo è in modalità automatica.
          </p>
        ) : (
          <ul className="space-y-1.5">
            {listaOperazioni.map((op, idx) => (
              <li
                key={`op-${idx}`}
                className="px-3.5 py-2 rounded-xl bg-white/50 border border-marrow-light/10 text-xs font-semibold text-marrow-deep"
              >
                {formatOperazione(op)}
              </li>
            ))}
          </ul>
        )}
      </div>

      {/* Storico istantanee */}
      <div className="space-y-2">
        <div className="flex items-center gap-1.5">
          <History className="h-3.5 w-3.5 text-primary" />
          <h4 className="text-xs font-black uppercase tracking-wider text-marrow-deep">
            Storico istantanee ({listaIstantanee.length})
          </h4>
        </div>

        {listaIstantanee.length === 0 ? (
          <p className="text-xs text-marrow-light font-medium rounded-xl bg-white/30 border border-marrow-light/10 px-3.5 py-3">
            Ancora nessuna compilazione registrata.
          </p>
        ) : (
          <div className="flex flex-col gap-2">
            {listaIstantanee.map((ist) => (
              <div
                key={ist.id}
                className="px-3.5 py-2.5 rounded-xl bg-white/55 border border-marrow-light/15 flex flex-col sm:flex-row sm:items-center justify-between gap-2"
              >
                <div className="space-y-0.5 min-w-0">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className="font-mono text-[11px] font-bold text-marrow-deep">
                      {ist.id}
                    </span>
                    {ist.viva && (
                      <span className="px-1.5 py-0.5 rounded-full text-[10px] font-black uppercase bg-emerald-500/15 text-emerald-800 border border-emerald-500/30">
                        Viva
                      </span>
                    )}
                    <span
                      className={`px-1.5 py-0.5 rounded-full text-[10px] font-black uppercase ${
                        ist.esito === 'ok'
                          ? 'bg-primary/10 text-primary'
                          : 'bg-destructive/10 text-destructive'
                      }`}
                    >
                      {ist.esito === 'ok' ? 'OK' : 'Errore'}
                    </span>
                  </div>
                  <p className="text-[11px] text-marrow-light font-medium">
                    {formatDateIt(ist.creataIl)} · {Math.round(ist.durataMs)} ms · {ist.righe.length} righe
                    {ist.errore?.message ? ` · ${ist.errore.message}` : ''}
                  </p>
                </div>

                {!ist.viva && ist.esito === 'ok' && (
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    disabled={busy}
                    onClick={() => void onRestoreIstantanea(ist.id)}
                    className="rounded-xl border-marrow-light/20 bg-white/80 hover:bg-white text-marrow-deep font-bold gap-1.5 self-start sm:self-center shrink-0"
                  >
                    <RotateCcw className="h-3.5 w-3.5" />
                    Ripristina
                  </Button>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
