import { useCallback, useEffect, useState } from 'react';
import { AppShell, type ActiveTab } from './components/AppShell';
import { OfferDetailDrawer } from './components/OfferDetailDrawer';
import { Toast } from './components/Toast';
import { fetchCategories, fetchLookupSummary, fetchSuppliers } from './lib/api';
import type {
  CategoryOut,
  CityFilter,
  LookupItem,
  LookupSummaryResponse,
  SupplierOut,
} from './lib/types';
import { LookupView } from './views/LookupView';
import { MenuImportView } from './views/MenuImportView';
import { SuppliersView } from './views/SuppliersView';

function resolveInitialTab(): ActiveTab {
  const path = window.location.pathname;
  if (path.startsWith('/menu')) return 'menu';
  if (path.startsWith('/suppliers')) return 'suppliers';
  return 'lookup';
}

export function App() {
  const [activeTab, setActiveTab] = useState<ActiveTab>(resolveInitialTab);
  const [cityCode, setCityCode] = useState<CityFilter>('HCM');

  const [summary, setSummary] = useState<LookupSummaryResponse | null>(null);
  const [categories, setCategories] = useState<CategoryOut[]>([]);
  const [suppliers, setSuppliers] = useState<SupplierOut[]>([]);
  const [metaLoading, setMetaLoading] = useState(true);
  const [metaError, setMetaError] = useState<string | null>(null);
  const [metaReloadTick, setMetaReloadTick] = useState(0);

  const [selectedOffer, setSelectedOffer] = useState<LookupItem | null>(null);
  const [toastMsg, setToastMsg] = useState<string | null>(null);

  const [presetCat, setPresetCat] = useState('');
  const [presetSup, setPresetSup] = useState('');
  const [presetQuery, setPresetQuery] = useState('');

  const showToast = useCallback((msg: string) => {
    setToastMsg(msg);
  }, []);

  useEffect(() => {
    if (!toastMsg) return;
    const t = window.setTimeout(() => setToastMsg(null), 3200);
    return () => window.clearTimeout(t);
  }, [toastMsg]);

  const handleCopy = useCallback(
    async (text: string, label: string) => {
      try {
        await navigator.clipboard.writeText(text);
        showToast(label);
      } catch {
        showToast('Không tự sao chép được — hãy bôi đen và copy thủ công');
      }
    },
    [showToast],
  );

  const handleTabChange = useCallback((tab: ActiveTab) => {
    setActiveTab(tab);
    const targetPath = tab === 'lookup' ? '/' : `/${tab}`;
    if (window.location.pathname !== targetPath) {
      window.history.pushState({}, '', targetPath);
    }
    window.scrollTo({ top: 0, behavior: 'auto' });
  }, []);

  useEffect(() => {
    const onPop = () => setActiveTab(resolveInitialTab());
    window.addEventListener('popstate', onPop);
    return () => window.removeEventListener('popstate', onPop);
  }, []);

  useEffect(() => {
    const ctrl = new AbortController();
    setMetaLoading(true);
    setMetaError(null);
    Promise.all([
      fetchLookupSummary(ctrl.signal),
      fetchCategories(ctrl.signal),
      fetchSuppliers({}, ctrl.signal),
    ])
      .then(([sum, cats, sups]) => {
        setSummary(sum);
        setCategories(cats);
        setSuppliers(sups);
      })
      .catch((err) => {
        if ((err as Error).name !== 'AbortError') setMetaError((err as Error).message);
      })
      .finally(() => {
        if (!ctrl.signal.aborted) setMetaLoading(false);
      });
    return () => ctrl.abort();
  }, [metaReloadTick]);

  const clearPreset = useCallback(() => {
    setPresetCat('');
    setPresetSup('');
    setPresetQuery('');
  }, []);

  return (
    <AppShell
      activeTab={activeTab}
      onTabChange={handleTabChange}
      cityCode={cityCode}
      onCityChange={setCityCode}
      summary={summary}
    >
      {activeTab === 'lookup' && (
        <LookupView
          cityCode={cityCode}
          summary={summary}
          categories={categories}
          suppliers={suppliers}
          initialCategoryCode={presetCat}
          initialSupplierId={presetSup}
          initialQuery={presetQuery}
          onClearPreset={clearPreset}
          selectedOfferId={selectedOffer?.offer.offer_id ?? null}
          onSelectOffer={setSelectedOffer}
          onCopy={handleCopy}
        />
      )}

      {activeTab === 'menu' && (
        <MenuImportView
          cityCode={cityCode}
          onCityChange={setCityCode}
          onJumpLookup={(q) => {
            setPresetQuery(q);
            handleTabChange('lookup');
          }}
          onInspectOffer={setSelectedOffer}
          onNotify={showToast}
        />
      )}

      {activeTab === 'suppliers' && (
        <SuppliersView
          cityCode={cityCode}
          suppliers={suppliers}
          summary={summary}
          loading={metaLoading}
          error={metaError}
          onRetry={() => setMetaReloadTick((t) => t + 1)}
          onOpenSupplierOffers={(supId) => {
            setPresetSup(supId);
            handleTabChange('lookup');
          }}
          onOpenCategoryOffers={(catCode) => {
            setPresetCat(catCode);
            handleTabChange('lookup');
          }}
          onCopy={handleCopy}
        />
      )}

      <OfferDetailDrawer
        item={selectedOffer}
        cityCode={cityCode}
        onClose={() => setSelectedOffer(null)}
        onSelectOffer={setSelectedOffer}
        onCopy={handleCopy}
      />

      <Toast message={toastMsg} />
    </AppShell>
  );
}
export default App;
