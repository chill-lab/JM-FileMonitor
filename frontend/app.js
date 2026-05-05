/* JM 知识管理面板 - 前端逻辑（CDN 版 Vue3 + Element Plus） */

// 前端启动耗时埋点：从 app.js 开始执行算起
const _FE_T0 = performance.now();
const _fePerf = (msg) => {
  const t = Math.round(performance.now() - _FE_T0);
  console.log(`[FE-PERF T+${t}ms] ${msg}`);
  // 同时尝试把关键节点回传给后端记录到 app.log
  try {
    if (window.pywebview && window.pywebview.api && window.pywebview.api.fe_perf) {
      window.pywebview.api.fe_perf(msg, t);
    }
  } catch (_) {}
};
_fePerf('app.js 开始执行');

const { createApp, ref, reactive, computed, onMounted, onBeforeUnmount, watch, h, defineComponent } = Vue;
_fePerf('Vue/ElementPlus 全局变量读取完成');

/** 分类 emoji / 显示顺序。 */
const CATEGORY_EMOJI = {
  '制度规范': '📋', '运营管理': '🎯', '培训资料': '🎓',
  '财务核算': '💰', '医疗业务': '🏥', '其他': '📎', '未分类': '❓',
};
const CATEGORY_ORDER = ['制度规范', '运营管理', '培训资料', '财务核算', '医疗业务', '其他', '未分类'];
function emojiOf(cat) { return CATEGORY_EMOJI[cat] || '📁'; }

function waitForApi(timeout = 8000) {
  return new Promise((resolve, reject) => {
    const t0 = Date.now();
    const tick = () => {
      if (window.pywebview && window.pywebview.api) return resolve(window.pywebview.api);
      if (Date.now() - t0 > timeout) return reject(new Error('PyWebview API 未就绪'));
      setTimeout(tick, 100);
    };
    tick();
  });
}

function escapeHtml(s) {
  return String(s || '')
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
}

/* highlight 优化：基于关键词列表预编译 regex；同列表多次调用时 hit cache */
let _hlRegexCache = { key: '', regexes: [] };
function buildHlRegexes(keywords) {
  const key = (keywords || []).join('\u0001');
  if (key === _hlRegexCache.key) return _hlRegexCache.regexes;
  const sorted = [...new Set((keywords || []).filter(k => k && k.length >= 1))]
    .sort((a, b) => b.length - a.length);
  const regexes = sorted.map(kw => {
    const esc = escapeHtml(kw).replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    return esc ? new RegExp(esc, 'gi') : null;
  }).filter(Boolean);
  _hlRegexCache = { key, regexes };
  return regexes;
}
function highlight(text, keywords) {
  const safe = escapeHtml(text);
  const regexes = buildHlRegexes(keywords);
  if (!regexes.length) return safe;
  let out = safe;
  for (const re of regexes) {
    out = out.replace(re, m => `<span class="kw-hit">${m}</span>`);
  }
  return out;
}

/** 虚拟滚动 - 网格版（自适应每行列数 + 固定项高度） */
const VirtualGrid = defineComponent({
  name: 'VirtualGrid',
  props: {
    items: { type: Array, default: () => [] },
    minItemWidth: { type: Number, default: 280 },   // 单元最小宽
    itemHeight: { type: Number, default: 240 },      // 单元固定高
    gap: { type: Number, default: 16 },
    buffer: { type: Number, default: 2 },            // 上下额外缓冲行
  },
  emits: ['item-click'],
  setup(props, { slots, emit }) {
    const scrollTop = ref(0);
    const containerW = ref(800);
    const viewportH = ref(600);
    const viewport = ref(null);

    const cols = computed(() => {
      const w = containerW.value;
      const c = Math.max(1, Math.floor((w + props.gap) / (props.minItemWidth + props.gap)));
      return c;
    });
    const rowH = computed(() => props.itemHeight + props.gap);
    const totalRows = computed(() => Math.ceil(props.items.length / cols.value));
    const totalH = computed(() => totalRows.value * rowH.value);
    const visibleRowCount = computed(() =>
      Math.ceil(viewportH.value / rowH.value) + props.buffer * 2);
    const startRow = computed(() =>
      Math.max(0, Math.floor(scrollTop.value / rowH.value) - props.buffer));
    const endRow = computed(() =>
      Math.min(totalRows.value, startRow.value + visibleRowCount.value));
    const offsetY = computed(() => startRow.value * rowH.value);

    function onScroll(e) { scrollTop.value = e.target.scrollTop; }
    function onResize() {
      if (!viewport.value) return;
      containerW.value = viewport.value.clientWidth;
      viewportH.value = viewport.value.clientHeight || 600;
    }
    let ro = null;
    onMounted(() => {
      onResize();
      window.addEventListener('resize', onResize);
      // 监听容器自身尺寸变化（侧边/抽屉影响）
      if (window.ResizeObserver && viewport.value) {
        ro = new ResizeObserver(onResize);
        ro.observe(viewport.value);
      }
    });
    onBeforeUnmount(() => {
      window.removeEventListener('resize', onResize);
      if (ro) { try { ro.disconnect(); } catch (e) {} }
    });

    return () => {
      const startIdx = startRow.value * cols.value;
      const endIdx = Math.min(props.items.length, endRow.value * cols.value);
      const slice = props.items.slice(startIdx, endIdx);
      const gridStyle = {
        display: 'grid',
        gridTemplateColumns: `repeat(${cols.value}, minmax(0, 1fr))`,
        gap: props.gap + 'px',
      };
      return h('div', {
        class: 'vgrid',
        ref: viewport,
        onScroll,
      }, [
        h('div', { class: 'vgrid-spacer', style: { height: totalH.value + 'px', position: 'relative' } }, [
          h('div', {
            class: 'vgrid-window',
            style: {
              ...gridStyle,
              transform: `translateY(${offsetY.value}px)`,
              position: 'absolute', left: 0, right: 0, top: 0,
              willChange: 'transform',
            },
          }, slice.map((item, i) => h('div', {
            key: item.id ?? (startIdx + i),
            style: { height: props.itemHeight + 'px', minWidth: 0 },
            onClick: () => emit('item-click', item),
          }, slots.default ? slots.default({ item, index: startIdx + i }) : null))),
        ]),
      ]);
    };
  },
});

/** 虚拟滚动 - 列表版（固定行高） */
const VirtualList = defineComponent({
  name: 'VirtualList',
  props: {
    items: { type: Array, default: () => [] },
    itemHeight: { type: Number, default: 90 },
    buffer: { type: Number, default: 5 },
  },
  emits: ['item-click'],
  setup(props, { slots, emit }) {
    const scrollTop = ref(0);
    const viewport = ref(null);
    const viewportH = ref(600);
    const total = computed(() => props.items.length * props.itemHeight);
    const visibleCount = computed(() =>
      Math.ceil(viewportH.value / props.itemHeight) + props.buffer * 2);
    const startIdx = computed(() =>
      Math.max(0, Math.floor(scrollTop.value / props.itemHeight) - props.buffer));
    const endIdx = computed(() =>
      Math.min(props.items.length, startIdx.value + visibleCount.value));
    const offsetY = computed(() => startIdx.value * props.itemHeight);
    function onScroll(e) { scrollTop.value = e.target.scrollTop; }
    function onResize() {
      if (viewport.value) viewportH.value = viewport.value.clientHeight || 600;
    }
    onMounted(() => { onResize(); window.addEventListener('resize', onResize); });
    onBeforeUnmount(() => window.removeEventListener('resize', onResize));
    return () => {
      const slice = props.items.slice(startIdx.value, endIdx.value);
      return h('div', { class: 'vlist', ref: viewport, onScroll }, [
        h('div', { class: 'vlist-spacer', style: { height: total.value + 'px' } }, [
          h('div', {
            class: 'vlist-window',
            style: { transform: `translateY(${offsetY.value}px)` },
          }, slice.map((item, i) => h('div', {
            key: item.id ?? (startIdx.value + i),
            style: { height: props.itemHeight + 'px' },
            onClick: () => emit('item-click', item),
          }, slots.default ? slots.default({ item, index: startIdx.value + i }) : null))),
        ]),
      ]);
    };
  },
});

const App = {
  components: { VirtualList, VirtualGrid },
  setup() {
    const api = ref(null);
    const appInfo = ref({});
    const stats = ref({ total: 0, by_category: {}, by_ext: {}, failed: 0 });
    const files = ref([]);
    const loading = ref(false);
    const viewMode = ref('card');
    const density = ref('compact');
    const autoUpdate = ref(true);
    const filter = reactive({ keyword: '', category: '', ext: '' });
    const lastKeyword = ref('');
    const scanning = ref(false);
    const scanProgress = ref({ phase: 'idle' });
    // 初始为 null = "检测中"状态（尚未拿到后端结果）
    // 第一次 app_info 拿到后会变成具体对象 → "Office + WPS 已就绪" / "未检测到"
    const office = ref(null);

    const prefsDlg = ref(false);
    const prefsEditing = reactive({ default_view: 'card', card_density: 'compact', auto_update: true });

    const incrDlg = reactive({ open: false, added: [], changed: [], removed: [] });

    // 卡片详情对话框（展开查看完整摘要）
    const detailDlg = reactive({ open: false, row: null });
    function openDetail(row) {
      detailDlg.row = row;
      detailDlg.open = true;
    }
    function closeDetail() {
      detailDlg.open = false;
      // 延迟清 row，避免关闭动画中 row 变 null 导致渲染报错
      setTimeout(() => { detailDlg.row = null; }, 300);
    }


    const diagDlg = ref(false);
    const diagTab = ref('overview');
    const diagHealth = ref(null);
    const diagLogLines = ref([]);
    const diagLogLevel = ref('');
    const diagLoading = ref(false);
    const newDirInput = ref('');

    const dirsDlg = ref(false);
    const watchDirs = ref([]);

    const searchInputRef = ref(null);
    const isMac = /Mac|iPhone|iPod|iPad/i.test(navigator.platform || '');
    const kbdHint = isMac ? '⌘K' : 'Ctrl K';

    const lastScanAt = ref(0);
    const nowTick = ref(Date.now());  // 用于驱动 relativeTime 重新计算

    let pollTimer = null, searchTimer = null, watchTimer = null, tickTimer = null;

    const categories = computed(() => {
      const by = stats.value.by_category || {};
      const keys = Object.keys(by);
      keys.sort((a, b) => {
        const ia = CATEGORY_ORDER.indexOf(a);
        const ib = CATEGORY_ORDER.indexOf(b);
        if (ia !== -1 && ib !== -1) return ia - ib;
        if (ia !== -1) return -1;
        if (ib !== -1) return 1;
        return (by[b] || 0) - (by[a] || 0);
      });
      return keys.map(k => ({ k, v: by[k], emoji: emojiOf(k) }));
    });
    const extOptions = computed(() => Object.keys(stats.value.by_ext || {}).sort());
    const hlTokens = computed(() => {
      const kw = (lastKeyword.value || '').trim();
      if (!kw) return [];
      return kw.split(/[\s,，、;；]+/).filter(t => t.length >= 1);
    });

    function officeLabel() {
      // null = 后端还没返回任何检测结果 → 显示"检测中"
      if (office.value === null) {
        return { text: '检测办公软件…', miss: false, loading: true };
      }
      const pieces = [];
      if (office.value.office && office.value.office.installed) pieces.push('Office');
      if (office.value.wps && office.value.wps.installed) pieces.push('WPS');
      if (!pieces.length) return { text: '未检测到 Office', miss: true };
      return { text: `${pieces.join(' + ')} 已就绪`, miss: false };
    }

    function relativeTime(ts) {
      // 引用 nowTick 让模板在 tickTimer 触发时重新计算
      const _ = nowTick.value;
      if (!ts) return '从未';
      const diff = Math.floor((Date.now() - ts) / 1000);
      if (diff < 60) return `${diff}秒前`;
      if (diff < 3600) return `${Math.floor(diff/60)}分钟前`;
      if (diff < 86400) return `${Math.floor(diff/3600)}小时前`;
      return `${Math.floor(diff/86400)}天前`;
    }

    async function reloadStats() { stats.value = await api.value.stats(); }
    async function reloadList() {
      loading.value = true;
      try {
        const kw = (filter.keyword || '').trim();
        lastKeyword.value = kw;
        files.value = await api.value.list_files(
          filter.category || null, filter.ext || null, kw || null, 5000, 0);
      } finally { loading.value = false; }
    }
    function onKeywordInput() {
      if (searchTimer) clearTimeout(searchTimer);
      searchTimer = setTimeout(reloadList, 300);
    }
    async function refreshAll() { await reloadStats(); await reloadList(); }

    function pollScanUntilDone(onDone) {
      if (pollTimer) clearInterval(pollTimer);
      pollTimer = setInterval(async () => {
        const p = await api.value.scan_progress();
        scanProgress.value = p;
        if (p.phase === 'done' || p.phase === 'error' || p.phase === 'idle') {
          clearInterval(pollTimer); pollTimer = null;
          scanning.value = false;
          lastScanAt.value = Date.now();
          await refreshAll();
          setTimeout(() => { refreshAll(); }, 300);
          if (onDone) onDone(p);
        }
      }, 600);
    }

    let lastSeenEventTs = 0;
    let watcherEventTimer = null;
    function startWatcherPolling() {
      if (watcherEventTimer) clearInterval(watcherEventTimer);
      watcherEventTimer = setInterval(async () => {
        try {
          const s = await api.value.watcher_status();
          if (!s || !s.ok) return;
          const ts = s.last_event_ts || 0;
          if (ts > lastSeenEventTs) {
            lastSeenEventTs = ts;
            setTimeout(() => checkIncremental(true), 800);
          }
        } catch (e) {}
      }, 2000);
    }

    async function startScan() {
      if (scanning.value) return;
      scanning.value = true;
      scanProgress.value = { phase: 'start' };
      const r = await api.value.scan_async(true);
      if (!r.ok) {
        ElementPlus.ElMessage.warning(r.error || '扫描启动失败');
        scanning.value = false; return;
      }
      pollScanUntilDone(p => {
        if (p.phase === 'done') {
          ElementPlus.ElMessage.success(`扫描完成：成功 ${p.ok || 0} / 失败 ${p.failed || 0}`);
        } else if (p.phase === 'error') {
          ElementPlus.ElMessage.error(p.error || '扫描出错');
        }
      });
    }

    function openFileLocal(row, ev) {
      if (ev) ev.stopPropagation();
      if (!row || !row.abs_path) return;
      const n = ElementPlus.ElNotification({
        title: '正在打开',
        message: `正在用本地应用打开《${row.file_name}》…`,
        type: 'info', duration: 0, showClose: false, position: 'bottom-right',
      });
      api.value.open_path(row.abs_path).then(r => {
        try { n.close(); } catch (e) {}
        if (r && r.ok) {
          ElementPlus.ElNotification({
            title: '✅ 已打开',
            message: `《${row.file_name}》已用本地应用打开`,
            type: 'success', duration: 2500, position: 'bottom-right',
          });
        } else {
          ElementPlus.ElNotification({
            title: '❌ 打开失败',
            message: (r && r.error) || '未知错误',
            type: 'error', duration: 4000, position: 'bottom-right',
          });
        }
      }).catch(err => {
        try { n.close(); } catch (e) {}
        ElementPlus.ElNotification({
          title: '❌ 打开异常',
          message: err.message || String(err),
          type: 'error', duration: 4000, position: 'bottom-right',
        });
      });
    }

    function openDataDir() { api.value.open_data_dir(); }
    function selectCategory(cat) { filter.category = cat || ''; reloadList(); }

    async function openPrefs() {
      const p = await api.value.get_prefs();
      prefsEditing.default_view = p.default_view || 'card';
      prefsEditing.card_density = p.card_density || 'compact';
      prefsEditing.auto_update = p.auto_update !== false;
      prefsDlg.value = true;
    }
    async function savePrefs() {
      await api.value.set_prefs({
        default_view: prefsEditing.default_view,
        card_density: prefsEditing.card_density,
        auto_update: prefsEditing.auto_update,
      });
      viewMode.value = prefsEditing.default_view;
      density.value = prefsEditing.card_density;
      autoUpdate.value = prefsEditing.auto_update;
      prefsDlg.value = false;
      ElementPlus.ElMessage.success('偏好已保存');
    }

    async function checkIncremental(silent = false) {
      try {
        const r = await api.value.check_changes();
        if (!r || !r.ok) return;
        const { added = [], changed = [], removed = [] } = r;
        const total = added.length + changed.length + removed.length;
        if (total === 0) {
          if (!silent) ElementPlus.ElMessage.info('监控目录没有变化');
          return;
        }
        if (autoUpdate.value) {
          ElementPlus.ElNotification({
            title: '📢 检测到文件变化',
            message: `新增 ${added.length} / 修改 ${changed.length} / 移除 ${removed.length}，正在自动更新…`,
            type: 'info', duration: 3000, position: 'bottom-right',
          });
          await triggerIncrementalScan();
          return;
        }
        Object.assign(incrDlg, { open: true, added, changed, removed });
      } catch (e) {
        console.warn('check_changes 失败：', e);
      }
    }

    async function triggerIncrementalScan() {
      if (scanning.value) return;
      scanning.value = true;
      scanProgress.value = { phase: 'start' };
      const r = await api.value.scan_async(true);
      if (!r.ok) {
        if (r.error && r.error.indexOf('扫描进行中') < 0) {
          ElementPlus.ElMessage.warning(r.error || '扫描启动失败');
        }
        scanning.value = false; return;
      }
      pollScanUntilDone(p => {
        if (p.phase === 'done') {
          ElementPlus.ElNotification({
            title: '✅ 知识库已更新',
            message: `新增/更新 ${p.ok || 0} 份${p.failed ? `，失败 ${p.failed}` : ''}`,
            type: 'success', duration: 3000, position: 'bottom-right',
          });
        }
      });
    }

    async function acceptIncremental() {
      incrDlg.open = false;
      await triggerIncrementalScan();
    }
    function dismissIncremental() { incrDlg.open = false; }

    function formatBytes(n) {
      if (!n) return '0 B';
      const u = ['B', 'KB', 'MB', 'GB'];
      let i = 0, x = n;
      while (x >= 1024 && i < u.length - 1) { x /= 1024; i++; }
      return x.toFixed(x >= 10 || i === 0 ? 0 : 1) + ' ' + u[i];
    }
    function fmtTime(ts) {
      if (!ts) return '';
      const d = new Date(ts * 1000);
      const p = (n) => String(n).padStart(2, '0');
      return `${d.getFullYear()}-${p(d.getMonth()+1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`;
    }

    async function openDiag() {
      diagDlg.value = true;
      diagTab.value = 'overview';
      await refreshHealth();
    }
    async function refreshHealth() {
      diagLoading.value = true;
      try {
        const r = await api.value.diag_health();
        if (r && r.ok) diagHealth.value = r;
        else ElementPlus.ElMessage.error((r && r.error) || '诊断查询失败');
      } finally { diagLoading.value = false; }
    }
    async function refreshLog() {
      diagLoading.value = true;
      try {
        const r = await api.value.diag_tail_log(500, diagLogLevel.value || null);
        if (r && r.ok) diagLogLines.value = r.lines || [];
      } finally { diagLoading.value = false; }
    }
    async function retryAllFailed() {
      const confirmed = await ElementPlus.ElMessageBox.confirm(
        '将重置所有解析失败的文件并重新尝试解析，确定继续？', '一键重试',
        { type: 'warning', confirmButtonText: '重试', cancelButtonText: '取消' }
      ).catch(() => false);
      if (!confirmed) return;
      const r = await api.value.diag_retry_and_scan();
      if (r && r.ok) {
        ElementPlus.ElMessage.success(`已重置 ${r.reset || 0} 份，正在重新解析…`);
        diagDlg.value = false;
        if (r.reset > 0) {
          scanning.value = true;
          scanProgress.value = { phase: 'start' };
          pollScanUntilDone(p => {
            if (p.phase === 'done') {
              ElementPlus.ElNotification({
                title: '✅ 重试完成',
                message: `成功 ${p.ok || 0}，仍失败 ${p.failed || 0}`,
                type: 'success', duration: 3000, position: 'bottom-right',
              });
            }
          });
        }
      } else {
        ElementPlus.ElMessage.error((r && r.error) || '重试失败');
      }
    }
    async function retryOne(fileId) {
      const r = await api.value.diag_retry_and_scan([fileId]);
      if (r && r.ok) {
        ElementPlus.ElMessage.success('已加入重试队列');
        setTimeout(refreshHealth, 1500);
      }
    }
    async function exportDiag() {
      diagLoading.value = true;
      try {
        const r = await api.value.diag_export();
        if (r && r.ok) {
          ElementPlus.ElNotification({
            title: '📦 已导出诊断包',
            message: `文件路径：${r.path}  大小：${formatBytes(r.size)}`,
            type: 'success', duration: 5000, position: 'bottom-right',
          });
          const lastSlash = Math.max(r.path.lastIndexOf('\\\\'), r.path.lastIndexOf('/'));
          if (lastSlash > 0) api.value.open_path(r.path.substring(0, lastSlash));
        } else {
          ElementPlus.ElMessage.error((r && r.error) || '导出失败');
        }
      } finally { diagLoading.value = false; }
    }
    async function openLogFile() {
      await api.value.diag_open_log_file();
    }

    async function loadWatchDirs() {
      try {
        const cfg = await api.value.get_config();
        watchDirs.value = (cfg && cfg.watch_dirs) || [];
      } catch (e) { console.warn('get_config 失败', e); }
    }
    async function openDirsDlg() {
      await loadWatchDirs();
      newDirInput.value = '';
      dirsDlg.value = true;
    }
    async function pickAndAddDir() {
      const r = await api.value.browse_dir();
      if (r && r.cancelled) return;
      if (!r || !r.ok) {
        ElementPlus.ElMessage.error((r && r.error) || '选择目录失败');
        return;
      }
      await addDirByPath(r.path);
    }
    async function addDirByPath(path) {
      if (!path) {
        ElementPlus.ElMessage.warning('请输入或选择目录路径');
        return;
      }
      const r = await api.value.add_watch_dir(path);
      if (r && r.ok) {
        ElementPlus.ElMessage.success(r.msg || `已添加监控目录：${path}`);
        newDirInput.value = '';
        await loadWatchDirs();
        if (diagDlg.value) await refreshHealth();
        setTimeout(() => checkIncremental(true), 500);
      } else {
        ElementPlus.ElMessage.error((r && r.error) || '添加失败');
      }
    }
    async function removeDir(path) {
      const ok = await ElementPlus.ElMessageBox.confirm(
        `确定不再监控"${path}"？\n已入库的知识记录不会被删除，只是停止监听新变化。`,
        '移除监控目录', { type: 'warning' }
      ).catch(() => false);
      if (!ok) return;
      const r = await api.value.remove_watch_dir(path);
      if (r && r.ok) {
        ElementPlus.ElMessage.success('已移除');
        await loadWatchDirs();
        if (diagDlg.value) await refreshHealth();
      } else {
        ElementPlus.ElMessage.error((r && r.error) || '移除失败');
      }
    }

    function onGlobalKeydown(e) {
      if ((e.metaKey || e.ctrlKey) && (e.key === 'k' || e.key === 'K')) {
        e.preventDefault();
        const el = searchInputRef.value;
        if (el && el.focus) el.focus();
      }
      if (e.key === 'Escape' && document.activeElement && document.activeElement.tagName === 'INPUT') {
        if (filter.keyword) {
          filter.keyword = '';
          reloadList();
        }
      }
    }

    onMounted(async () => {
      _fePerf('onMounted 触发');
      window._splashStatus && window._splashStatus('正在连接后端…');
      try {
        api.value = await waitForApi();
        _fePerf('pywebview.api 就绪');
      } catch (e) {
        document.body.innerHTML =
          '<div style="padding:40px;color:#f56c6c">PyWebview API 未就绪：' + e.message + '</div>';
        return;
      }
      window._splashStatus && window._splashStatus('正在加载应用信息…');
      appInfo.value = await api.value.app_info();
      // 后端会在 Api.__init__ 时后台预热 Office 检测。如果 app_info 返回已包含 office 结果，
      // 直接拿来用——避免"Vue onMounted 偶发性跳过 detect_office 调用"的时序问题。
      if (appInfo.value && appInfo.value.office) {
        office.value = appInfo.value.office;
        _fePerf('Office 状态从 app_info 获取');
      }

      try {
        const p = await api.value.get_prefs();
        viewMode.value = p.default_view || 'card';
        density.value = p.card_density || 'compact';
        autoUpdate.value = p.auto_update !== false;
      } catch (e) { console.warn('get_prefs 失败', e); }

      async function tryDetectOffice(retry = 1) {
        try {
          const r = await api.value.detect_office();
          if (r && (typeof r === 'object')) {
            office.value = r;
            return true;
          }
        } catch (e) { console.warn('detect_office 失败', e); }
        if (retry > 0) {
          await new Promise(r => setTimeout(r, 800));
          return tryDetectOffice(retry - 1);
        }
        return false;
      }
      // 兜底：如果 app_info 里还没有 office 结果（预热尚未完成），主动再查一次。
      // 已有结果时不重复调用，避免 PyWebview 串行 Bridge 浪费耗时。
      if (!appInfo.value || !appInfo.value.office) {
        window._splashStatus && window._splashStatus('正在检测办公软件…');
        await tryDetectOffice(2);
        _fePerf('Office 检测完成（兜底路径）');
      }

      window._splashStatus && window._splashStatus('正在加载知识库…');
      loadWatchDirs();
      await refreshAll();
      _fePerf('refreshAll 完成');

      // 核心数据齐了，立即隐藏 splash —— 用户进入主界面
      window._splashHide && window._splashHide();

      setTimeout(async () => {
        const p = await api.value.scan_progress();
        if (p.phase && p.phase !== 'idle' && p.phase !== 'done') {
          scanning.value = true; scanProgress.value = p;
          pollScanUntilDone();
        }
      }, 800);

      setTimeout(() => checkIncremental(true), 2500);
      watchTimer = setInterval(() => checkIncremental(true), 10 * 1000);
      startWatcherPolling();
      window.addEventListener('keydown', onGlobalKeydown);

      // 状态栏"X 分钟前"自动刷新（每 30s 触发一次）
      tickTimer = setInterval(() => { nowTick.value = Date.now(); }, 30 * 1000);
    });

    onBeforeUnmount(() => {
      if (pollTimer) clearInterval(pollTimer);
      if (searchTimer) clearTimeout(searchTimer);
      if (watchTimer) clearInterval(watchTimer);
      if (watcherEventTimer) clearInterval(watcherEventTimer);
      if (tickTimer) clearInterval(tickTimer);
      window.removeEventListener('keydown', onGlobalKeydown);
    });

    return {
      appInfo, stats, files, loading, viewMode, density, filter, hlTokens,
      scanning, scanProgress, categories, extOptions, office, officeLabel,
      prefsDlg, prefsEditing, incrDlg, detailDlg, openDetail, closeDetail,
      diagDlg, diagTab, diagHealth, diagLogLines, diagLogLevel, diagLoading, newDirInput,
      dirsDlg, watchDirs,
      searchInputRef, kbdHint, lastScanAt,
      refreshAll, reloadList, startScan, openFileLocal, openDataDir, selectCategory,
      onKeywordInput, highlight, emojiOf,
      openPrefs, savePrefs,
      checkIncremental, acceptIncremental, dismissIncremental,
      openDiag, refreshHealth, refreshLog, retryAllFailed, retryOne,
      exportDiag, openLogFile, pickAndAddDir, addDirByPath, removeDir,
      openDirsDlg, loadWatchDirs,
      formatBytes, fmtTime, relativeTime,
    };
  },
  template: `
  <div class="app-layout">

    <!-- ============ 顶部工具栏 1：品牌 + 搜索 + 操作 ============ -->
    <div class="toolbar-1">
      <div class="brand">
        <div class="logo">🗂</div>
        <div>
          <div class="name">JM 知识库</div>
        </div>
      </div>

      <div class="search-box">
        <el-input ref="searchInputRef" v-model="filter.keyword"
                  placeholder="搜索文件、摘要、关键词、章节…"
                  clearable @input="onKeywordInput" @clear="reloadList" />
        <span class="search-kbd" v-if="!filter.keyword">{{ kbdHint }}</span>
      </div>

      <div class="toolbar-actions">
        <span class="status-badge" :class="{miss: officeLabel().miss}">
          <span class="dot"></span>{{ officeLabel().text }}
        </span>
        <button class="icon-btn" title="监控目录" @click="openDirsDlg">
          📂
          <span v-if="watchDirs.length" class="badge" style="background:var(--c-primary)">{{ watchDirs.length }}</span>
        </button>
        <button class="icon-btn" title="系统诊断" @click="openDiag">
          🩺
          <span v-if="stats.failed" class="badge">{{ stats.failed }}</span>
        </button>
        <button class="icon-btn" title="显示偏好" @click="openPrefs">⚙️</button>
        <button class="icon-btn primary" :disabled="scanning" @click="startScan"
                :title="scanning ? '扫描中…' : '扫描更新'">
          {{ scanning ? '⏳' : '🔄' }}
        </button>
      </div>
    </div>

    <!-- ============ 顶部工具栏 2：分类 + 类型 + 视图 ============ -->
    <div class="toolbar-2">
      <div class="scroll-x">
        <span class="pill" :class="{active: !filter.category}" @click="selectCategory('')">
          全部 <span class="count">{{ stats.total }}</span>
        </span>
        <span class="pill" v-for="c in categories" :key="c.k"
              :class="{active: filter.category === c.k}" @click="selectCategory(c.k)">
          <span>{{ c.emoji }}</span>{{ c.k }}
          <span class="count">{{ c.v }}</span>
        </span>
      </div>
      <div class="right">
        <span class="pill" :class="{active: !filter.ext}" @click="filter.ext=''; reloadList()"
              style="font-size:13px">
          全部类型
        </span>
        <span class="pill" v-for="e in extOptions" :key="e"
              :class="{active: filter.ext === e}" @click="filter.ext=e; reloadList()"
              style="font-size:13px">
          <span :class="'dot dot-' + e.replace('.','')"></span>
          {{ e.replace('.','').toUpperCase() }}
        </span>
        <div class="segmented" style="margin-left:8px">
          <span class="seg" :class="{active: viewMode==='card'}" @click="viewMode='card'">▦ 卡片</span>
          <span class="seg" :class="{active: viewMode==='list'}" @click="viewMode='list'">≡ 列表</span>
        </div>
      </div>
    </div>

    <!-- ============ 主内容区 ============ -->
    <div class="main" v-loading="loading">

      <!-- 扫描进度（液态玻璃浮层） -->
      <div v-if="scanning" class="scan-progress">
        <el-progress
          :percentage="scanProgress.total ? Math.round((scanProgress.done||0)*100/scanProgress.total) : 0"
          :status="scanProgress.phase === 'error' ? 'exception' : ''" />
        <div class="meta">
          {{ scanProgress.phase }} · {{ scanProgress.done || 0 }} / {{ scanProgress.total || 0 }}
          <span v-if="scanProgress.current"> · {{ scanProgress.current }}</span>
        </div>
      </div>

      <!-- 空状态 -->
      <div v-if="!loading && files.length === 0" class="empty">
        <div class="empty-icon">{{ watchDirs.length ? '🔍' : '📂' }}</div>
        <template v-if="!watchDirs.length">
          <div class="empty-title">还没有配置任何监控目录</div>
          <div class="empty-desc">添加目录后，自动扫描其中的 Word / PPT / Excel / PDF 文件</div>
          <el-button type="primary" size="large" round @click="openDirsDlg">
            添加监控目录
          </el-button>
        </template>
        <template v-else-if="filter.keyword || filter.category || filter.ext">
          <div class="empty-title">没有匹配的知识记录</div>
          <div class="empty-desc">试试清空筛选条件，或换个关键词</div>
        </template>
        <template v-else>
          <div class="empty-title">监控目录中暂无可识别的文件</div>
          <div class="empty-desc">支持 .pdf / .docx / .pptx / .xlsx</div>
          <el-button round @click="startScan">重新扫描</el-button>
        </template>
      </div>

      <!-- 卡片视图（虚拟滚动 grid） -->
      <virtual-grid v-else-if="viewMode==='card'"
                    :items="files"
                    :min-item-width="density==='comfortable' ? 360 : 300"
                    :item-height="density==='comfortable' ? 310 : 260"
                    :gap="16"
                    @item-click="openFileLocal">
        <template #default="{item: row}">
          <div class="knowledge-card" style="height:100%">
            <div class="kc-head">
              <div class="kc-title" v-html="highlight(row.file_name, hlTokens)"></div>
              <span class="kc-ext-badge" :class="row.ext.replace('.','')">
                {{ row.ext.replace('.','') }}
              </span>
            </div>
            <div class="kc-path" :title="row.abs_path">{{ row.abs_path }}</div>
            <div class="kc-meta">
              <span class="cat-tag">{{ emojiOf(row.category) }} {{ row.category || '未分类' }}</span>
              <el-tag size="small" type="warning" v-if="row.parse_status==='failed'">解析失败</el-tag>
            </div>
            <div class="kc-summary">
              <span v-if="row.parse_status==='failed'" class="failed-tag">⚠ {{ row.parse_error }}</span>
              <span v-else v-html="highlight(row.summary || '（无摘要）', hlTokens)"></span>
            </div>
            <div v-if="row.outline && row.outline.length" class="kc-meta kc-outlines">
              <span v-for="(o,i) in row.outline.slice(0,3)" :key="i" class="outline-tag">{{ o }}</span>
              <span v-if="row.outline.length>3" style="font-size:11px;color:var(--c-text-3);align-self:center">
                +{{ row.outline.length - 3 }}
              </span>
            </div>
            <!-- 展开按钮（右下角悬浮）-->
            <button class="kc-expand-btn" @click.stop="openDetail(row)" title="展开查看完整摘要">
              <span>⤢</span>
            </button>
          </div>
        </template>
      </virtual-grid>

      <!-- 列表视图 -->
      <div v-else class="list-table">
        <div class="row-head">
          <div>标题 / 路径</div>
          <div>分类</div>
          <div>类型</div>
          <div>核心摘要 / 章节</div>
          <div style="text-align:center">操作</div>
        </div>
        <div class="vlist-host">
          <virtual-list :items="files" :item-height="92" @item-click="openFileLocal">
            <template #default="{item}">
              <div class="row-item">
                <div style="min-width:0">
                  <div class="row-title" v-html="highlight(item.file_name, hlTokens)"></div>
                  <div class="row-path">{{ item.abs_path }}</div>
                </div>
                <div>
                  <span class="cat-tag">{{ emojiOf(item.category) }} {{ item.category || '未分类' }}</span>
                </div>
                <div>
                  <span class="kc-ext-badge" :class="item.ext.replace('.','')">
                    {{ item.ext.replace('.','') }}
                  </span>
                </div>
                <div style="min-width:0">
                  <div class="row-summary">
                    <span v-if="item.parse_status==='failed'" class="failed-tag">⚠ {{ item.parse_error }}</span>
                    <span v-else v-html="highlight(item.summary || '（无摘要）', hlTokens)"></span>
                  </div>
                  <div class="row-outline" v-if="item.outline && item.outline.length">
                    <span v-for="(o,i) in item.outline.slice(0,3)" :key="i" class="outline-tag">{{ o }}</span>
                    <span v-if="item.outline.length>3" style="font-size:11px;color:var(--c-text-3)">
                      +{{ item.outline.length - 3 }}
                    </span>
                  </div>
                </div>
                <div style="text-align:center">
                  <el-button size="small" type="primary" plain round
                             @click.stop="openFileLocal(item, $event)">
                    本地打开
                  </el-button>
                </div>
              </div>
            </template>
          </virtual-list>
        </div>
      </div>
    </div>

    <!-- ============ 底部状态栏 ============ -->
    <div class="statusbar">
      <span>共 <b style="color:var(--c-text)">{{ stats.total }}</b> 份知识</span>
      <div class="sep"></div>
      <span>{{ watchDirs.length }} 个监控目录</span>
      <div class="sep"></div>
      <span v-if="filter.keyword">检索结果：{{ files.length }} 份</span>
      <span v-else-if="filter.category || filter.ext">筛选结果：{{ files.length }} 份</span>
      <span v-else>显示全部</span>
      <div class="right">
        <span v-if="lastScanAt">最近扫描：{{ relativeTime(lastScanAt) }}</span>
        <span v-else>v{{ appInfo.version }}</span>
      </div>
    </div>

    <!-- ============ 监控目录对话框 ============ -->
    <el-dialog v-model="dirsDlg" title="📂 监控目录管理" width="640px">
      <div style="margin-bottom:14px;color:var(--c-text-2);font-size:14px;line-height:1.7">
        程序会持续监控这些目录中 .pdf / .docx / .pptx / .xlsx 文件的变化，
        自动提炼摘要并更新到知识库。<b>支持多个目录，动态增删立即生效。</b>
      </div>
      <div style="margin-bottom:14px;display:flex;gap:8px">
        <el-input v-model="newDirInput" placeholder="例如 D:\\医院资料\\运营管理\\" clearable
                  @keyup.enter="addDirByPath(newDirInput)">
          <template #append>
            <el-button @click="addDirByPath(newDirInput)">添加</el-button>
          </template>
        </el-input>
        <el-button type="primary" @click="pickAndAddDir">📁 浏览选择…</el-button>
      </div>
      <el-table :data="watchDirs.map((p,i)=>({idx:i+1, path:p}))" stripe
                empty-text="尚未配置任何监控目录" max-height="360">
        <el-table-column prop="idx" label="#" width="50" />
        <el-table-column prop="path" label="目录路径">
          <template #default="{row}">
            <code style="font-size:12px;color:var(--c-primary)">{{ row.path }}</code>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="180">
          <template #default="{row}">
            <el-button size="small" @click="openFileLocal({abs_path: row.path, file_name: row.path.split(/[/\\\\]/).pop() || row.path})">
              在资源管理器
            </el-button>
            <el-button size="small" type="danger" plain @click="removeDir(row.path)">移除</el-button>
          </template>
        </el-table-column>
      </el-table>
      <div style="margin-top:14px;padding:12px 16px;background:var(--c-primary-soft);border-radius:10px;color:var(--c-text-2);font-size:13px;line-height:1.7">
        💡 <b>使用提示：</b><br>
        · 添加目录后会自动检测其中的现有文件并提炼摘要<br>
        · 文件被新增/修改/删除时，系统会在 2-3 秒内自动响应<br>
        · 移除监控目录不会删除已入库的知识记录
      </div>
      <template #footer>
        <el-button @click="dirsDlg = false">完成</el-button>
      </template>
    </el-dialog>

    <!-- ============ 卡片详情对话框（展开查看完整摘要/章节/路径）============ -->
    <el-dialog
      :model-value="detailDlg.open"
      @update:model-value="v => v ? null : closeDetail()"
      :show-close="true"
      width="720px"
      class="kc-detail-dlg"
      append-to-body>
      <template #header>
        <div class="kc-detail-header" v-if="detailDlg.row">
          <span class="kc-ext-badge" :class="detailDlg.row.ext.replace('.','')">
            {{ detailDlg.row.ext.replace('.','') }}
          </span>
          <div class="kc-detail-title" v-html="highlight(detailDlg.row.file_name, hlTokens)"></div>
        </div>
      </template>
      <div v-if="detailDlg.row" class="kc-detail-body">
        <!-- 元信息块 -->
        <div class="kc-detail-meta">
          <span class="cat-tag">{{ emojiOf(detailDlg.row.category) }} {{ detailDlg.row.category || '未分类' }}</span>
          <el-tag size="small" type="warning" v-if="detailDlg.row.parse_status==='failed'">解析失败</el-tag>
          <el-tag size="small" type="info" v-if="detailDlg.row.size">
            📦 {{ formatBytes(detailDlg.row.size) }}
          </el-tag>
          <el-tag size="small" type="info" v-if="detailDlg.row.mtime">
            🕒 {{ fmtTime(detailDlg.row.mtime * 1000) }}
          </el-tag>
        </div>

        <!-- 文件路径 -->
        <div class="kc-detail-section">
          <div class="kc-detail-label">📂 文件路径</div>
          <div class="kc-detail-path">{{ detailDlg.row.abs_path }}</div>
        </div>

        <!-- 完整摘要 -->
        <div class="kc-detail-section" v-if="detailDlg.row.parse_status !== 'failed'">
          <div class="kc-detail-label">✨ 完整摘要</div>
          <div class="kc-detail-summary" v-html="highlight(detailDlg.row.summary || '（无摘要）', hlTokens)"></div>
        </div>

        <!-- 解析错误（失败时）-->
        <div class="kc-detail-section" v-else>
          <div class="kc-detail-label">⚠ 解析错误</div>
          <div class="kc-detail-summary failed-tag">{{ detailDlg.row.parse_error }}</div>
        </div>

        <!-- 关键词（若有）-->
        <div class="kc-detail-section" v-if="detailDlg.row.keywords && detailDlg.row.keywords.length">
          <div class="kc-detail-label">🏷 关键词</div>
          <div class="kc-detail-keywords">
            <span v-for="(kw,i) in detailDlg.row.keywords" :key="i" class="outline-tag">{{ kw }}</span>
          </div>
        </div>

        <!-- 章节大纲（全量）-->
        <div class="kc-detail-section" v-if="detailDlg.row.outline && detailDlg.row.outline.length">
          <div class="kc-detail-label">
            📑 章节大纲 <span style="color:var(--c-text-3);font-weight:normal;font-size:12px">（共 {{ detailDlg.row.outline.length }} 项）</span>
          </div>
          <div class="kc-detail-outlines">
            <span v-for="(o,i) in detailDlg.row.outline" :key="i" class="outline-tag">{{ o }}</span>
          </div>
        </div>
      </div>
      <template #footer>
        <el-button @click="closeDetail">关闭</el-button>
        <el-button type="primary" v-if="detailDlg.row" @click="openFileLocal(detailDlg.row); closeDetail()">
          📂 用本地应用打开
        </el-button>
      </template>
    </el-dialog>

    <!-- ============ 偏好对话框 ============ -->
    <el-dialog v-model="prefsDlg" title="⚙️ 显示偏好" width="480px">
      <el-form label-width="130px">
        <el-form-item label="默认视图">
          <el-radio-group v-model="prefsEditing.default_view">
            <el-radio-button label="card">▦ 卡片视图</el-radio-button>
            <el-radio-button label="list">≡ 列表视图</el-radio-button>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="卡片密度">
          <el-radio-group v-model="prefsEditing.card_density">
            <el-radio-button label="compact">紧凑</el-radio-button>
            <el-radio-button label="comfortable">舒适</el-radio-button>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="检测到变化时">
          <el-radio-group v-model="prefsEditing.auto_update">
            <el-radio-button :label="true">自动更新</el-radio-button>
            <el-radio-button :label="false">先弹窗询问</el-radio-button>
          </el-radio-group>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="prefsDlg = false">取消</el-button>
        <el-button type="primary" @click="savePrefs">保存</el-button>
      </template>
    </el-dialog>

    <!-- ============ 增量提示对话框（手动模式） ============ -->
    <el-dialog v-model="incrDlg.open" title="📢 监控目录有新变化" width="520px"
               :close-on-click-modal="false">
      <div style="line-height:1.85">
        <div v-if="incrDlg.added.length">
          <b style="color:var(--c-green)">🆕 新增 {{ incrDlg.added.length }} 份：</b>
          <ul style="margin:6px 0 12px 20px;max-height:160px;overflow:auto">
            <li v-for="(p,i) in incrDlg.added.slice(0,50)" :key="i" style="font-size:12px;color:var(--c-text-2)">
              {{ p }}
            </li>
          </ul>
        </div>
        <div v-if="incrDlg.changed.length">
          <b style="color:var(--c-orange)">✏ 修改 {{ incrDlg.changed.length }} 份</b>
        </div>
        <div v-if="incrDlg.removed.length">
          <b style="color:var(--c-red)">🗑 已移除 {{ incrDlg.removed.length }} 份</b>
        </div>
        <div style="margin-top:14px;color:var(--c-text-3);font-size:13px">
          是否立即分析这些变化并更新知识库？
        </div>
      </div>
      <template #footer>
        <el-button @click="dismissIncremental">稍后</el-button>
        <el-button type="primary" @click="acceptIncremental">立即更新</el-button>
      </template>
    </el-dialog>

    <!-- ============ 诊断抽屉 ============ -->
    <el-drawer v-model="diagDlg" :size="'72%'" direction="rtl">
      <template #header><span>🩺 系统诊断</span></template>
      <div style="padding:0 16px" v-loading="diagLoading">
        <el-tabs v-model="diagTab" @tab-change="(t)=>{ if(t==='logs') refreshLog(); else refreshHealth(); }">

          <el-tab-pane label="📊 总览" name="overview">
            <div v-if="!diagHealth" style="color:var(--c-text-3);padding:40px;text-align:center">加载中…</div>
            <div v-else class="diag-grid">
              <div class="diag-card">
                <div class="diag-card-title">🧩 应用信息</div>
                <div><b>{{ diagHealth.app.name }}</b>  v{{ diagHealth.app.version }}  (build {{ diagHealth.app.build }})</div>
                <div>运行模式：{{ diagHealth.app.frozen ? '🧊 打包版' : '🛠 开发版' }}</div>
                <div>状态：<el-tag :type="diagHealth.failed_files.length ? 'warning' : 'success'" size="small">
                  {{ diagHealth.failed_files.length ? '存在解析失败' : '运行正常' }}</el-tag></div>
              </div>
              <div class="diag-card">
                <div class="diag-card-title">📁 存储</div>
                <div>数据目录：<code>{{ diagHealth.paths.data_dir }}</code></div>
                <div>数据库：{{ formatBytes(diagHealth.sizes.db_bytes) }}  ·  日志：{{ formatBytes(diagHealth.sizes.logs_bytes) }}  ·  缓存：{{ formatBytes(diagHealth.sizes.cache_bytes) }}</div>
                <div style="margin-top:6px">
                  <el-button size="small" @click="openDataDir">打开数据目录</el-button>
                  <el-button size="small" @click="openLogFile">查看日志文件</el-button>
                </div>
              </div>
              <div class="diag-card">
                <div class="diag-card-title">📊 数据</div>
                <div>总文件数：<b>{{ diagHealth.stats.total }}</b></div>
                <div>按类型：<el-tag v-for="(v,k) in diagHealth.stats.by_ext" :key="k" size="small" style="margin-right:4px">{{k}}: {{v}}</el-tag></div>
                <div>按分类：<el-tag v-for="(v,k) in diagHealth.stats.by_category" :key="k" size="small" style="margin-right:4px">{{emojiOf(k)}} {{k}}: {{v}}</el-tag></div>
                <div v-if="diagHealth.stats.failed">⚠ 解析失败：<b style="color:var(--c-orange)">{{ diagHealth.stats.failed }}</b> 份</div>
              </div>
              <div class="diag-card">
                <div class="diag-card-title">🖥 本地办公软件</div>
                <div>Microsoft Office：
                  <el-tag :type="diagHealth.office.office.installed ? 'success' : 'info'" size="small">
                    {{ diagHealth.office.office.installed ? '✅ 已安装' : '未检测到' }}
                  </el-tag>
                </div>
                <div>WPS Office：
                  <el-tag :type="diagHealth.office.wps.installed ? 'success' : 'info'" size="small">
                    {{ diagHealth.office.wps.installed ? '✅ 已安装' : '未检测到' }}
                  </el-tag>
                </div>
                <div v-if="!diagHealth.office.any" style="color:var(--c-orange);margin-top:4px">
                  ⚠ 未检测到任何办公软件，建议安装 WPS Office。
                </div>
              </div>
              <div class="diag-card" style="grid-column:1 / -1">
                <div class="diag-card-title">⚠ 近期错误日志</div>
                <div v-if="!diagHealth.recent_errors.length" style="color:var(--c-green)">✅ 近期无错误日志</div>
                <div v-else class="log-viewer" style="max-height:240px">
                  <div v-for="(l,i) in diagHealth.recent_errors" :key="i" class="log-line"
                       :class="{err: l.line.includes('[ERROR]'), warn: l.line.includes('[WARN')}">
                    {{ l.line }}
                  </div>
                </div>
              </div>
              <div style="grid-column:1 / -1;display:flex;gap:8px">
                <el-button type="primary" @click="refreshHealth">🔄 刷新</el-button>
                <el-button @click="exportDiag">📤 导出诊断包</el-button>
                <span style="color:var(--c-text-3);font-size:12px;margin-left:8px;align-self:center">
                  导出包含：日志 + 配置 + 数据库结构（不含文件内容）
                </span>
              </div>
            </div>
          </el-tab-pane>

          <el-tab-pane name="failed">
            <template #label>
              <span>⚠ 解析失败 <el-badge v-if="diagHealth && diagHealth.failed_files.length" :value="diagHealth.failed_files.length" /></span>
            </template>
            <div v-if="diagHealth">
              <div v-if="!diagHealth.failed_files.length" style="padding:40px;text-align:center;color:var(--c-green)">
                <div style="font-size:48px;opacity:.6">✅</div>
                <div style="margin-top:12px">所有文件都已成功解析</div>
              </div>
              <template v-else>
                <div style="margin-bottom:10px">
                  <el-button type="primary" @click="retryAllFailed">🔁 一键全部重试</el-button>
                  <span style="color:var(--c-text-3);font-size:12px;margin-left:8px">共 {{ diagHealth.failed_files.length }} 份失败</span>
                </div>
                <el-table :data="diagHealth.failed_files" stripe>
                  <el-table-column prop="file_name" label="文件" min-width="200" />
                  <el-table-column prop="ext" label="类型" width="80" />
                  <el-table-column prop="parse_error" label="错误" min-width="280">
                    <template #default="{row}">
                      <span style="color:var(--c-orange);font-size:12px">{{ row.parse_error }}</span>
                    </template>
                  </el-table-column>
                  <el-table-column label="操作" width="160">
                    <template #default="{row}">
                      <el-button size="small" type="primary" plain @click="retryOne(row.id)">重试</el-button>
                      <el-button size="small" @click="openFileLocal(row)">本地打开</el-button>
                    </template>
                  </el-table-column>
                </el-table>
              </template>
            </div>
          </el-tab-pane>

          <el-tab-pane label="📜 日志" name="logs">
            <div style="display:flex;gap:8px;margin-bottom:10px">
              <el-radio-group v-model="diagLogLevel" size="small" @change="refreshLog">
                <el-radio-button label="">全部</el-radio-button>
                <el-radio-button label="INFO">INFO</el-radio-button>
                <el-radio-button label="WARN">WARN</el-radio-button>
                <el-radio-button label="ERROR">ERROR</el-radio-button>
              </el-radio-group>
              <el-button size="small" @click="refreshLog">🔄 刷新</el-button>
              <el-button size="small" @click="openLogFile">在本地打开日志文件</el-button>
              <span style="color:var(--c-text-3);font-size:12px;align-self:center">共 {{ diagLogLines.length }} 行</span>
            </div>
            <div class="log-viewer" style="height:calc(100vh - 280px)">
              <div v-for="(l,i) in diagLogLines" :key="i" class="log-line"
                   :class="{err: l.includes('[ERROR]'), warn: l.includes('[WARN')}">
                {{ l }}
              </div>
              <div v-if="!diagLogLines.length" style="color:var(--c-text-3);padding:20px;text-align:center">（无日志）</div>
            </div>
          </el-tab-pane>
        </el-tabs>
      </div>
    </el-drawer>
  </div>
  `
};

_fePerf('Vue 即将 mount');
const _vueApp = createApp(App).use(ElementPlus);
_vueApp.mount('#app');
_fePerf('Vue mount() 调用完成（onMounted 异步触发中）');

// splash 状态更新工具：让用户知道在干什么
window._splashStatus = (txt) => {
  const el = document.getElementById('splash-status');
  if (el) el.textContent = txt;
};
// 暴露隐藏 splash 的方法，由 onMounted 完成核心初始化后调用
window._splashHide = () => {
  const el = document.getElementById('splash');
  if (el) {
    el.classList.add('gone');
    setTimeout(() => el.remove(), 350);  // 动画结束后移除节点
  }
  _fePerf('splash 隐藏，UI 完全可用');
};
// 兜底：如果 onMounted 7 秒内还没隐藏 splash（极端情况），强制隐藏避免用户被卡
setTimeout(() => {
  if (document.getElementById('splash')) {
    console.warn('[splash] 7s 兜底强制隐藏');
    window._splashHide();
  }
}, 7000);
