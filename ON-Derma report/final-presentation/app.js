// ON.Derma 최종발표 슬라이드 엔진 (11장 · 3D 아키텍처 · 16종 BSTI · 실서비스 시뮬레이션 영상)
(function () {
  const assetEl = document.getElementById('asset-map');
  const ASSETS = assetEl ? JSON.parse(assetEl.textContent) : null;
  const assetSrc = (key, extOverride) => {
    if (ASSETS && ASSETS[key]) return ASSETS[key];
    const ext = extOverride || (key.startsWith('qr-') ? 'svg' : 'webp');
    return `assets/${key}.${ext}`;
  };
  document.querySelectorAll('img[data-asset]').forEach((img) => {
    img.src = assetSrc(img.dataset.asset);
  });

  const slides = [...document.querySelectorAll('.slide')];
  const isPresenter = new URLSearchParams(location.search).has('presenter');
  const TOTAL_MIN = slides.reduce((s, el) => s + Number(el.dataset.min || 0), 0);
  const reduced = false;
  const byId = (id) => document.getElementById(id);

  let bc = null;
  try { bc = new BroadcastChannel('onderma-final-deck-v2'); } catch (_) {}
  let presenterWin = null;

  let cur = 0;
  let step = 0;
  let startedAt = Number(sessionStorage.getItem('onderma_startedAt')) || 0;
  let shownSlide = -1;

  const stepsOf = (i) => slides[i].querySelectorAll('.step');

  function syncOut() {
    const payload = { type: 'onderma-sync', cur, step, startedAt };
    try { bc?.postMessage(payload); } catch (_) {}
    try { if (presenterWin && !presenterWin.closed) presenterWin.postMessage(payload, '*'); } catch (_) {}
    try { if (window.opener && !window.opener.closed) window.opener.postMessage(payload, '*'); } catch (_) {}
  }

  function updateDock() {
    const chip = byId('dock-page');
    if (!chip) return;
    const stLen = stepsOf(cur).length;
    chip.textContent = `${String(cur + 1).padStart(2, '0')} / ${String(slides.length).padStart(2, '0')}` +
      (stLen ? ` · 단계 ${step}/${stLen}` : '');
  }

  function render(i, s, from) {
    cur = Math.max(0, Math.min(slides.length - 1, i));
    const maxStep = stepsOf(cur).length;
    step = Math.max(0, Math.min(maxStep, s));
    const entered = cur !== shownSlide;
    if (entered && shownSlide >= 0 && !isPresenter) {
      slides[shownSlide].dispatchEvent(new CustomEvent('leave'));
    }
    shownSlide = cur;

    slides.forEach((el, k) => {
      el.classList.toggle('active', k === cur);
      el.classList.toggle('past', k < cur);
    });
    // .step 중 기본 shown 표시된 요소는 단계 0에서도 유지
    stepsOf(cur).forEach((el, k) => {
      if (el.dataset.initShown === '1') {
        el.classList.add('shown');
      } else {
        el.classList.toggle('shown', k < step);
      }
    });

    history.replaceState(null, '', location.pathname + location.search + '#' + (cur + 1));
    document.documentElement.style.setProperty('--p', slides.length > 1 ? cur / (slides.length - 1) : 1);
    updateDock();

    if (!isPresenter) {
      slides[cur].dispatchEvent(new CustomEvent('enter', { detail: { step, entered } }));
    }
    if (!startedAt && (cur > 0 || step > 0)) {
      startedAt = Date.now();
      try { sessionStorage.setItem('onderma_startedAt', String(startedAt)); } catch (_) {}
    }
    if (from !== 'remote') syncOut();
    if (isPresenter) renderPresenter();
  }

  // 초기 .step.shown 마킹 보존
  document.querySelectorAll('.step.shown').forEach((el) => { el.dataset.initShown = '1'; });

  function next() {
    const st = stepsOf(cur);
    let nextStep = step + 1;
    while (nextStep <= st.length && st[nextStep - 1]?.dataset.initShown === '1') nextStep++;
    if (nextStep <= st.length) render(cur, nextStep);
    else if (cur < slides.length - 1) render(cur + 1, 0);
  }
  function prev() {
    const st = stepsOf(cur);
    let prevStep = step - 1;
    while (prevStep > 0 && st[prevStep - 1]?.dataset.initShown === '1') prevStep--;
    if (step > 0 && prevStep >= 0) render(cur, prevStep);
    else if (cur > 0) render(cur - 1, stepsOf(cur - 1).length);
  }

  window.deckNav = { next, prev, go: (idx) => render(idx, 0) };

  function toggleFullscreen() {
    if (document.fullscreenElement) document.exitFullscreen().catch(() => {});
    else document.documentElement.requestFullscreen().catch(() => {});
  }
  function toggleOverview() { document.body.classList.toggle('overview'); }
  function openPresenter() {
    const url = location.pathname + '?presenter#' + (cur + 1);
    presenterWin = window.open(url, 'ondermaPresenter', 'width=1080,height=740,resizable=yes');
    if (presenterWin) {
      setTimeout(syncOut, 350);
      return;
    }
    document.querySelector('.toast')?.remove();
    const t = document.createElement('div');
    t.className = 'toast';
    t.innerHTML = '브라우저 팝업이 차단되었습니다. <a target="_blank" rel="noopener">발표자 창 새 탭으로 열기 ↗</a>';
    t.querySelector('a').href = url;
    document.body.append(t);
    setTimeout(() => t.remove(), 6000);
  }
  window.deckActions = { toggleFullscreen, toggleOverview, openPresenter };

  // 키보드 단축키 (한글 IME 대응 e.code)
  addEventListener('keydown', (e) => {
    const dlg = byId('sub-modal');
    if (dlg && dlg.open) {
      if (e.key === 'Escape') dlg.close();
      return;
    }
    if (e.target.matches('input, textarea, select')) return;
    const k = e.key;
    if (['ArrowRight', 'ArrowDown', ' ', 'PageDown', 'Enter'].includes(k)) {
      if (k === ' ' && e.target.closest('button, a')) return;
      e.preventDefault(); next();
    } else if (['ArrowLeft', 'ArrowUp', 'PageUp', 'Backspace'].includes(k)) {
      e.preventDefault(); prev();
    } else if (k === 'Home') { e.preventDefault(); render(0, 0); }
    else if (k === 'End') { e.preventDefault(); render(slides.length - 1, 0); }
    else if (e.metaKey || e.ctrlKey || e.altKey) return;
    else if (e.code === 'KeyF') { e.preventDefault(); toggleFullscreen(); }
    else if (e.code === 'KeyO') { e.preventDefault(); toggleOverview(); }
    else if (e.code === 'KeyB') { e.preventDefault(); document.body.classList.toggle('blackout'); }
    else if (e.code === 'KeyP') { e.preventDefault(); openPresenter(); }
    else if (e.code === 'KeyD') { e.preventDefault(); slides[cur].dispatchEvent(new CustomEvent('demo')); }
    else if (e.code === 'KeyR') {
      e.preventDefault();
      startedAt = 0;
      try { sessionStorage.removeItem('onderma_startedAt'); } catch (_) {}
      syncOut();
      if (isPresenter) renderPresenter();
    }
  });

  slides.forEach((el, i) => el.addEventListener('click', (e) => {
    if (document.body.classList.contains('overview')) {
      e.preventDefault();
      document.body.classList.remove('overview');
      render(i, 0);
    }
  }));
  document.querySelectorAll('[data-goto]').forEach((btn) => {
    btn.addEventListener('click', () => render(Number(btn.dataset.goto) - 1, 0));
  });

  // 터치 스와이프
  let tx = null;
  addEventListener('touchstart', (e) => {
    if (e.target.closest('input, button, a, dialog, .face-viewport')) { tx = null; return; }
    tx = e.touches[0].clientX;
  }, { passive: true });
  addEventListener('touchend', (e) => {
    if (tx === null) return;
    const dx = e.changedTouches[0].clientX - tx;
    if (Math.abs(dx) > 55) dx < 0 ? next() : prev();
    tx = null;
  }, { passive: true });

  // 동기화 수신
  const onSync = (data) => {
    if (!data || data.type !== 'onderma-sync') return;
    if (data.startedAt !== undefined) {
      startedAt = data.startedAt;
      try {
        if (startedAt) sessionStorage.setItem('onderma_startedAt', String(startedAt));
        else sessionStorage.removeItem('onderma_startedAt');
      } catch (_) {}
    }
    if (data.cur !== cur || data.step !== step) render(data.cur, data.step, 'remote');
    else if (isPresenter) renderPresenter();
  };
  if (bc) bc.onmessage = ({ data }) => onSync(data);
  addEventListener('message', ({ data }) => onSync(data));

  // 1600x900 무대 스케일링
  const fit = () => {
    document.documentElement.style.setProperty('--scale', Math.min(innerWidth / 1600, innerHeight / 900));
  };
  addEventListener('resize', fit);
  fit();

  // 발표자 창
  function notesHtml(t) {
    const seg = t.split(' / ');
    if (seg.length < 2) return `<p class="now">${t}</p>`;
    const activeIdx = Math.min(step, seg.length - 1);
    return seg.map((x, i) => `<p class="${i === activeIdx ? 'now' : i < activeIdx ? 'done' : ''}">${x}</p>`).join('');
  }
  function renderPresenter() {
    let box = byId('presenter');
    if (!box) {
      document.body.classList.add('is-presenter');
      box = document.createElement('div');
      box.id = 'presenter';
      document.body.append(box);
    }
    const title = (el) => el?.dataset.title || el?.querySelector('h1,h2')?.textContent.trim() || '발표 종료';
    const target = slides.slice(0, cur).reduce((s, el) => s + Number(el.dataset.min || 0), 0);
    const elapsed = startedAt ? (Date.now() - startedAt) / 60000 : 0;
    const diff = elapsed - target;
    const mmss = (m) => `${Math.floor(m)}:${String(Math.floor((Math.abs(m) % 1) * 60)).padStart(2, '0')}`;
    box.innerHTML = `
      <div class="p-top">
        <div class="p-time"><b>${mmss(elapsed)}</b> <span style="font-size:24px;color:#8b95a1">/ 목표 ${TOTAL_MIN.toFixed(1)}분</span>
          <span class="${diff > 0.6 ? 'late' : 'ok'}">${startedAt ? (diff > 0.6 ? `+${mmss(diff)} 초과` : '페이스 순조로움') : '→ 키를 누르면 타이머 시작'}</span>
        </div>
        <div class="p-nav">
          <button class="btn outline" id="p-prev">← 이전</button>
          <button class="btn" id="p-next">다음 단계 →</button>
        </div>
      </div>
      <div class="p-now">${cur + 1} / ${slides.length}장 · ${title(slides[cur])} <small>(권장 ${slides[cur].dataset.min || 1}분)</small></div>
      <div class="p-step">현재 단계 ${step} / ${stepsOf(cur).length}
        ${slides[cur].dataset.act ? `<div><span class="p-act">직접 시연 포인트 · ${slides[cur].dataset.act} (또는 D 키 자동 시연)</span></div>` : ''}
      </div>
      <div class="p-notes">${notesHtml(slides[cur].dataset.notes || '')}</div>
      <div class="p-next">다음 슬라이드 → ${title(slides[cur + 1])}</div>
      <div class="p-keys"><span>단축키: →/Space 다음 · ← 이전 · D 자동 시연 · O 전체 보기 · R 타이머 초기화 · B 블랙아웃</span><span>ON.Derma 캡스톤 최종발표</span></div>
    `;
    box.querySelector('#p-prev').onclick = prev;
    box.querySelector('#p-next').onclick = next;
    box.querySelector('.p-notes .now')?.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
  }
  if (isPresenter) setInterval(renderPresenter, 1000);

  // ==================== 슬라이드별 인터랙티브 위젯 ====================
  if (!isPresenter) {
    // 1. 표지 (1장): 4단계 스캔 필 자동 순환 (캐릭터 없음)
    const coverPills = [...document.querySelectorAll('#cover-step-strip .cover-step-pill')];
    const COVER_HUD = [
      { title: '01 기초 보습 · 각질 들뜸 사전 완화', sub: '세안 직후 판테놀·히알루론산 수분 레이어링', tag: 'STEP 01' },
      { title: '02 베이스 밀착 · 물먹인 퍼프 수직 두드림', sub: '양 볼 붉은기·마찰 자극을 최소화하며 얇게 밀착', tag: 'STEP 02' },
      { title: '03 국소 커버 · 코 옆 잡티 4곳 정밀 타겟팅', sub: '두꺼운 전체 커버 대신 결점 부위만 콕 찍어 경계 완화', tag: 'STEP 03' },
      { title: '04 보송 마무리 · 유분광 정돈 & 본품 매칭', sub: 'T존 유분 블러 마무리 + 근거 성분 올리브영 본품 추천', tag: 'STEP 04' },
    ];
    let coverIdx = 0;
    if (coverPills.length === 4 && !reduced) {
      setInterval(() => {
        if (!byId('s-cover')?.classList.contains('active')) return;
        coverIdx = (coverIdx + 1) % 4;
        coverPills.forEach((p, k) => p.classList.toggle('active-step', k === coverIdx));
        const h = COVER_HUD[coverIdx];
        if (byId('cover-hud-title')) byId('cover-hud-title').textContent = h.title;
        if (byId('cover-hud-sub')) byId('cover-hud-sub').textContent = h.sub;
        if (byId('cover-hud-tag')) byId('cover-hud-tag').textContent = h.tag;
      }, 1600);
    }

    // 2. 차별화전략 (5장 좌측): 2D 실사 4단계 체험 (기본 Step 4 완성본 · 직접 드래그 와이프)
    const MAKEUP_STEPS = [
      { idx: 1, badge: 'AFTER 01 보습', label: '01 보습 · 스포이트 수분 도포', desc: '건조한 양 볼·이마에 기초 수분 레이어를 채워 각질 들뜸을 예방합니다. (커버 전 단계)' },
      { idx: 2, badge: 'AFTER 02 베이스', label: '02 베이스 · 쿠션 퍼프 밀착', desc: '퍼프로 볼 안쪽부터 얇게 두드려 양 볼 붉은기와 피부톤을 정돈합니다.' },
      { idx: 3, badge: 'AFTER 03 커버', label: '03 커버 · 컨실러 잡티 4곳 타겟팅', desc: '두꺼운 전체 커버 대신 코 옆·볼 잡티 4곳만 정밀하게 커버합니다.' },
      { idx: 4, badge: 'AFTER 04 완성', label: '04 마무리 · 파우더 브러시 완성', desc: '반경 7px 분리형 박스 블러로 T존 유분광을 정돈하고 은은한 블러셔로 보송하게 마무리합니다.' },
    ];
    const faceAfter = byId('face-after');
    const afterBadge = byId('after-badge');
    const studioStatus = byId('studio-status');
    const studioDesc = byId('studio-desc');
    const wipeRange = byId('wipe-range');
    const faceViewport = byId('face-viewport');

    function setMakeupTool(stepIdx) {
      const info = MAKEUP_STEPS[stepIdx - 1];
      if (!info) return;
      if (faceAfter) faceAfter.src = assetSrc(`face-${info.idx}`);
      if (afterBadge) afterBadge.textContent = info.badge;
      if (studioStatus) studioStatus.textContent = info.label;
      if (studioDesc) studioDesc.textContent = info.desc;
      document.querySelectorAll('.tool-btn').forEach((b) => {
        b.classList.toggle('on', Number(b.dataset.mstep) === stepIdx);
      });
    }
    document.querySelectorAll('.tool-btn').forEach((b) => {
      b.addEventListener('click', () => setMakeupTool(Number(b.dataset.mstep)));
    });
    function setWipePct(pct) {
      const clamped = Math.max(0, Math.min(100, Math.round(pct)));
      if (faceViewport) faceViewport.style.setProperty('--wipe', clamped + '%');
      if (wipeRange) wipeRange.value = String(clamped);
    }
    if (wipeRange) {
      wipeRange.addEventListener('input', () => setWipePct(Number(wipeRange.value)));
    }
    if (faceViewport) {
      let dragging = false;
      const updateFromPtr = (e) => {
        const r = faceViewport.getBoundingClientRect();
        const pct = ((e.clientX - r.left) / Math.max(1, r.width)) * 100;
        setWipePct(pct);
      };
      faceViewport.addEventListener('pointerdown', (e) => {
        dragging = true;
        faceViewport.setPointerCapture(e.pointerId);
        updateFromPtr(e);
      });
      faceViewport.addEventListener('pointermove', (e) => { if (dragging) updateFromPtr(e); });
      faceViewport.addEventListener('pointerup', () => { dragging = false; });
      faceViewport.addEventListener('pointercancel', () => { dragging = false; });
    }
    setMakeupTool(4);
    setWipePct(50);

    // 3. 차별화전략 (5장 우측): 바우만 4축 16유형 전체 인터랙티브 선택기 (SkinTest.tsx 100% 일치)
    const BSTI_MAP = {
      DRNT: { img: 'cozy_soft_dog', name: '보송포근 가나디', tagline: '장벽은 튼튼하지만 수분 충전이 필요한 보송 피부', tip: '기초 보습 후 1~2분 흡수시킨 뒤 촉촉한 제형을 퍼프로 얇게 밀착시키면 들뜸 없이 깔끔해요.' },
      DRNW: { img: 'moisture_otter', name: '보습차곡 수달', tagline: '수분과 탄력 영양을 차곡차곡 채워야 하는 피부', tip: '매트한 파운데이션보다 보습감 있는 베이스를 얇게 펴 바르고 눈가·팔자는 소량만 두드려 주세요.' },
      DSNT: { img: 'calm_down_cat', name: '진정포근 냥이', tagline: '수분이 부족하고 작은 자극에도 쉽게 붉어지는 섬세한 피부', tip: '브러시 마찰보다 촉촉한 퍼프로 가볍게 두드려 밀착시키고, 붉은기는 그린 코렉터로 얇게 보정하세요.' },
      DSNW: { img: 'gentle_koala', name: '토닥보호 코알라', tagline: '진정 보습과 장벽·탄력 보호가 동시에 필요한 피부', tip: '스킨케어를 충분히 흡수시킨 뒤 수분감 있는 쿠션·파운데이션을 마찰 없이 얇게 레이어링하세요.' },
      DRPT: { img: 'ingredient_explorer_squirrel', name: '맑음도토리 다람쥐', tagline: '자극엔 강하지만 건조함과 잡티 관리가 중요한 피부', tip: '자외선 차단제를 꼼꼼히 바른 뒤 촉촉한 베이스를 올리고, 잡티는 컨실러로 국소 부위만 커버하세요.' },
      DRPW: { img: 'sun_guard_hedgehog', name: '빛지킴 고슴도치', tagline: '보습·미백·자외선 차단의 3중 케어가 핵심인 피부', tip: '두껍게 가리기보다 수분 광채 베이스로 톤을 정돈하고 잡티 부위만 컨실러로 커버하세요.' },
      DSPT: { img: 'barrier_guard_bear', name: '포근방패 곰', tagline: '예민함과 건조, 색소 자국을 순하게 다독여야 하는 피부', tip: '두꺼운 커버는 들뜸을 유발하므로 수분 프라이머 후 얇은 베이스 + 포인트 컨실러 조합이 안전해요.' },
      DSPW: { img: 'barrier_panda', name: '든든보호 판다', tagline: '세심한 장벽 보호와 저자극 안티에이징이 필요한 피부', tip: '수분 앰플·크림으로 속건조를 잡은 뒤 촉촉한 제형을 퍼프로 가볍게 두드려 얇은 윤광을 연출하세요.' },
      ORNT: { img: 'dewy_serum_bunny', name: '산뜻촉촉 토끼', tagline: '유분만 조절하면 가장 건강하고 안정적인 밸런스 피부', tip: '세미매트 베이스를 얇게 밀착시키고 유분이 올라오는 T존·코 옆만 파우더로 가볍게 쓸어주세요.' },
      ORNW: { img: 'fresh_penguin', name: '차곡산뜻 펭귄', tagline: '피지는 넉넉하지만 속탄력과 광노화 케어가 필요한 피부', tip: '모공·잔주름에 끼이지 않도록 프라이머를 소량 사용하고 세미매트 베이스를 얇게 펴 발라주세요.' },
      OSNT: { img: 'passionate_hamster', name: '토닥토닥 햄찌', tagline: '유분과 수분 부족·민감함이 공존하는 수부지 진정 피부', tip: '유분기가 많은 기초는 줄이고 산뜻한 수분 베이스 후 밀착력 있는 쿠션을 퍼프로 얇게 두드려 주세요.' },
      OSNW: { img: 'comfort_lamb', name: '편안보호 양', tagline: '산뜻한 진정 케어와 자외선·탄력 관리가 필요한 피부', tip: '두꺼운 파운데이션은 모공 끼임과 무너짐을 유발하니 얇은 세미매트 베이스로 피부결을 정돈하세요.' },
      ORPT: { img: 'routine_swan', name: '맑은빛 백조', tagline: '유분 조절과 투명한 피부 톤 케어가 포인트인 피부', tip: '다크닝이 오기 쉬우므로 유분 프라이머 후 반 톤 화사하고 보송한 베이스를 얇게 밀착시켜 주세요.' },
      ORPW: { img: 'sunny_deer', name: '빛지킴 사슴', tagline: '피지 케어와 자외선 차단·항산화 루틴이 핵심인 피부', tip: '유분을 잡아주는 베이스로 다크닝을 예방하고, 잡티는 픽싱력 있는 컨실러로 얇게 터치해 주세요.' },
      OSPT: { img: 'quick_fix_fox', name: '살금진정 여우', tagline: '트러블 진정과 흔적 케어를 동시에 챙겨야 하는 피부', tip: '트러블 부위에 자극이 가지 않도록 깨끗한 퍼프를 쓰고, 붉은기·자국은 얇은 레이어링으로 커버하세요.' },
      OSPW: { img: 'careful_raccoon', name: '조심조심 라쿤', tagline: '유분·진정·흔적·탄력을 세심하게 밸런싱해야 하는 피부', tip: '기초 단계를 가볍게 줄여 밀림을 방지하고, 세미매트 베이스를 얇게 밀착시킨 뒤 T존만 파우더 처리하세요.' },
    };
    const bstiState = ['D', 'S', 'P', 'T'];
    function renderBsti() {
      const code = bstiState.join('');
      const d = BSTI_MAP[code];
      if (!d) return;
      const img = byId('bsti-img');
      if (img) {
        img.src = assetSrc(d.img);
        img.classList.remove('pop');
        void img.offsetWidth;
        img.classList.add('pop');
        setTimeout(() => img.classList.remove('pop'), 320);
      }
      if (byId('bsti-code')) byId('bsti-code').textContent = code;
      if (byId('bsti-name')) byId('bsti-name').textContent = d.name;
      if (byId('bsti-tagline')) byId('bsti-tagline').textContent = d.tagline;
      if (byId('bsti-tip')) byId('bsti-tip').textContent = d.tip;
      document.querySelectorAll('#bsti-axes-picker .axis-group').forEach((grp) => {
        const axIdx = Number(grp.dataset.axis);
        grp.querySelectorAll('.axis-btn').forEach((btn) => {
          btn.classList.toggle('on', btn.dataset.val === bstiState[axIdx]);
        });
      });
    }
    document.querySelectorAll('#bsti-axes-picker .axis-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        const axIdx = Number(btn.closest('.axis-group').dataset.axis);
        bstiState[axIdx] = btn.dataset.val;
        renderBsti();
      });
    });
    renderBsti();

    // 4. 주요 설계내용 (6장): 3D 아키텍처 인터랙티브 틸트 · 경로 전환 · 노드 인스펙터
    const stage3d = byId('stage-3d');
    const ARCH_DETAILS = {
      fe: {
        title: '01 · Client & Edge (Vercel · Next.js 16 · React 19)',
        desc: '1024² 정합 실사 HTML5 2D Canvas(오프스크린 박스 블러), SVG FaceZoneMap 6문항 문진, BSTI 16유형 진단, 3탭 리포트를 제공하며 /api 단일 오리진 리버스 프록시로 백엔드와 안전하게 통신합니다.',
        k: '핵심 역할',
        v: '체험 UX · /api 프록시',
      },
      auth: {
        title: '02 · Auth & State (FastAPI · OAuth 2.0 · Modal Volume)',
        desc: '자체 비밀번호를 저장하지 않는 카카오·Google OAuth 2.0 전용 간편 로그인과 즉시 회원탈퇴(DELETE /api/auth/me)를 제공하며, 인증·탈퇴 직후 Modal Persistent Volume에 즉시 영속화합니다.',
        k: '보안·영속성',
        v: '비밀번호 미저장 · 영속 볼륨',
      },
      ai: {
        title: '03 · Dual GPU AI Engine (Modal L4 GPU · Gemma 4 12B · ChromaDB)',
        desc: '로컬 macOS(MLX)와 클라우드 Linux(CUDA 4-bit)로 자동 분기합니다. ko-sroberta 임베딩으로 출처 감사 완료 지식 13,107건을 RAG 검색해 4단계 가이드를 생성하고, 누락 단계는 Antigravity CLI가 보완 병합합니다.',
        k: '추론 파이프라인',
        v: 'RAG 13,107건 · 듀얼 추론',
      },
      db: {
        title: '04 · Deterministic Verification (Python · SQLite · Pytest 302+)',
        desc: '상품 추천을 LLM에서 완전히 분리해 환각을 원천 차단합니다. 올리브영 TOP 100 이종 증정품 기획세트 42건을 분리한 순수 본품 58건(누적 2,707건)을 코드로 매칭해 예산·제형 변경 시 1초 미만으로 재조회합니다.',
        k: '품질 보증',
        v: '환각 0건 · 재조회 <1초',
      },
    };
    function selectArchNode(key) {
      const d = ARCH_DETAILS[key];
      if (!d) return;
      document.querySelectorAll('.node3d').forEach((n) => n.classList.toggle('selected', n.dataset.node === key));
      if (byId('insp-title')) byId('insp-title').textContent = d.title;
      if (byId('insp-desc')) byId('insp-desc').textContent = d.desc;
      if (byId('insp-k')) byId('insp-k').textContent = d.k;
      if (byId('insp-v')) byId('insp-v').textContent = d.v;
    }
    document.querySelectorAll('.node3d').forEach((n) => {
      n.addEventListener('click', () => selectArchNode(n.dataset.node));
    });
    document.querySelectorAll('#arch-modes .arch-mode-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        const flow = btn.dataset.flow;
        if (stage3d) stage3d.dataset.flow = flow;
        document.querySelectorAll('#arch-modes .arch-mode-btn').forEach((b) => b.classList.toggle('on', b === btn));
        if (flow === 'fast') selectArchNode('db');
        else if (flow === 'gen') selectArchNode('ai');
      });
    });
    if (stage3d && !reduced) {
      stage3d.addEventListener('pointermove', (e) => {
        const r = stage3d.getBoundingClientRect();
        const rx = ((e.clientX - r.left) / r.width - 0.5) * 2;
        const ry = ((e.clientY - r.top) / r.height - 0.5) * 2;
        stage3d.style.setProperty('--arch-rx', rx.toFixed(3));
        stage3d.style.setProperty('--arch-ry', ry.toFixed(3));
      });
      stage3d.addEventListener('pointerleave', () => {
        stage3d.style.setProperty('--arch-rx', '0');
        stage3d.style.setProperty('--arch-ry', '0');
      });
    }
    selectArchNode('fe');

    // 5. 수익화 ① (7장): 구독 요금제 모달 라이트박스
    const subModal = byId('sub-modal');
    byId('btn-sub-modal')?.addEventListener('click', () => subModal?.showModal());
    byId('close-sub-modal')?.addEventListener('click', () => subModal?.close());
    subModal?.addEventListener('click', (e) => { if (e.target === subModal) subModal.close(); });

    // 6. 수익화 ② (8장): 보수적 손익 & EXIT 계산기 — 한국어 억/만 원 단위 정밀 포맷
    function formatMan(man) {
      const v = Math.round(man);
      if (v >= 10000) {
        const eok = Math.floor(v / 10000);
        const rem = v % 10000;
        return rem === 0
          ? `${eok.toLocaleString('ko-KR')}억 원`
          : `${eok.toLocaleString('ko-KR')}억 ${rem.toLocaleString('ko-KR')}만 원`;
      }
      return `${v.toLocaleString('ko-KR')}만 원`;
    }

    const mauInput = byId('sim-mau');
    const brandInput = byId('sim-brands');
    function updateSim() {
      if (!mauInput || !brandInput) return;
      const mau = Number(mauInput.value);
      const brands = Number(brandInput.value);
      const subUsers = Math.round(mau * 0.02);
      const subYr = Math.round(subUsers * 0.19 * 12);
      const ordersMo = Math.round(mau * 0.05);
      const affYr = Math.round(ordersMo * 0.084 * 12);
      const adsYr = brands * 30 * 12;
      const revYr = subYr + affYr + adsYr;
      const costYr = Math.round((35 + (mau / 15000) * 15) * 12);
      const sdeYr = Math.max(0, revYr - costYr);
      const exitRaw = sdeYr * 3;
      const isBaseline = mau === 15000 && brands === 5;
      const exitRounded = Math.round(exitRaw / 10) * 10;

      byId('sim-mau-v').textContent = mau.toLocaleString('ko-KR') + '명';
      byId('sim-brands-v').textContent = brands + '개사';
      byId('sim-sub').textContent = `연 ${formatMan(subYr)} (유료 ${subUsers.toLocaleString('ko-KR')}명)`;
      byId('sim-aff').textContent = `연 ${formatMan(affYr)} (월 ${ordersMo.toLocaleString('ko-KR')}건 · 840원)`;
      byId('sim-ads').textContent = `연 ${formatMan(adsYr)} (${brands}개사)`;
      byId('sim-rev').textContent = `연 ${formatMan(revYr)}`;
      byId('sim-cost').textContent = `− 연 ${formatMan(costYr)}`;
      byId('sim-sde').textContent = `연 ${formatMan(sdeYr)}`;

      const exitEl = byId('sim-exit');
      const exitText = isBaseline ? '약 8,000만 원' : `약 ${formatMan(exitRounded)}`;
      exitEl.textContent = exitText;
      exitEl.style.fontSize = exitText.includes('억') ? '54px' : '66px';
      byId('sim-exit-sub').textContent = isBaseline
        ? `산식 ${formatMan(exitRaw)} (연 순이익 ${formatMan(sdeYr)} × 보수적 하단 3배 · 가정)`
        : `연 순이익 ${formatMan(sdeYr)} × Acquire.com 하단 3배 (가정)`;

      const tot = Math.max(1, revYr);
      byId('sb-sub').style.width = ((subYr / tot) * 100).toFixed(1) + '%';
      byId('sb-aff').style.width = ((affYr / tot) * 100).toFixed(1) + '%';
      byId('sb-ads').style.width = ((adsYr / tot) * 100).toFixed(1) + '%';
    }
    mauInput?.addEventListener('input', updateSim);
    brandInput?.addEventListener('input', updateSim);
    byId('btn-sim-reset')?.addEventListener('click', () => {
      mauInput.value = 15000;
      brandInput.value = 5;
      updateSim();
    });
    updateSim();

    // 7. 서비스시연 (10장): 실서비스 7단계 시뮬레이션 영상 플레이어 + 챕터 점프
    const demoVideo = byId('demo-video');
    const vPlayBtn = byId('v-play-btn');
    const vSeek = byId('v-seek');
    const vTime = byId('v-time');
    const vChapterLbl = byId('v-chapter-lbl');
    const tPath = byId('t-path');
    const tourTabs = [...document.querySelectorAll('#tour-tabs .tour-tab')];

    let chapters = [
      { idx: 1, title: '① 실사 4단계 체험', path: '/', time: 0 },
      { idx: 2, title: '② 부위 맵 6문항 문진', path: '/consultation', time: 8.3 },
      { idx: 3, title: '③ BSTI 16유형 진단', path: '/skin-type', time: 12.3 },
      { idx: 4, title: '④ 맞춤 바르는 순서', path: '/guide/live', time: 17.0 },
      { idx: 5, title: '⑤ 문헌 근거 추천 성분', path: '/guide/live?tab=ingredients', time: 21.5 },
      { idx: 6, title: '⑥ 올리브영 본품 비교', path: '/guide/live?tab=products', time: 25.0 },
      { idx: 7, title: '⑦ Plus 월 1,900원 모달', path: '/?membership=plus', time: 30.0 },
    ];

    const chapEl = byId('demo-chapters');
    if (chapEl) {
      try {
        const parsed = JSON.parse(chapEl.textContent);
        if (parsed?.chapters?.length) chapters = parsed.chapters;
      } catch (_) {}
    } else {
      fetch('assets/demo-chapters.json')
        .then((r) => (r.ok ? r.json() : null))
        .then((d) => { if (d?.chapters?.length) chapters = d.chapters; })
        .catch(() => {});
    }

    function initDemoVideo() {
      if (!demoVideo) return;
      const vidDataEl = byId('video-asset');
      if (vidDataEl && vidDataEl.textContent.trim().length > 100) {
        try {
          const b64 = vidDataEl.textContent.trim();
          const bin = atob(b64);
          const bytes = new Uint8Array(bin.length);
          for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
          const blob = new Blob([bytes], { type: 'video/mp4' });
          demoVideo.src = URL.createObjectURL(blob);
        } catch (_) {
          demoVideo.src = 'assets/demo-tour.mp4';
        }
      } else {
        demoVideo.src = 'assets/demo-tour.mp4';
      }
    }
    initDemoVideo();

    const fmtSec = (s) => {
      if (!Number.isFinite(s) || s < 0) return '0:00';
      const m = Math.floor(s / 60);
      const sec = Math.floor(s % 60);
      return `${m}:${String(sec).padStart(2, '0')}`;
    };

    function syncVideoUI() {
      if (!demoVideo) return;
      const t = demoVideo.currentTime || 0;
      const dur = demoVideo.duration || 0;
      if (dur > 0 && vSeek) {
        vSeek.max = String(dur);
        vSeek.value = String(t);
      }
      if (vTime) vTime.textContent = `${fmtSec(t)} / ${fmtSec(dur)}`;
      let activeIdx = 0;
      for (let i = 0; i < chapters.length; i++) {
        if (t + 0.15 >= chapters[i].time) activeIdx = i;
      }
      const ch = chapters[activeIdx];
      tourTabs.forEach((b, k) => b.classList.toggle('on', k === activeIdx));
      if (ch) {
        if (vChapterLbl) vChapterLbl.textContent = ch.title;
        if (tPath) tPath.textContent = ch.path;
      }
      if (vPlayBtn) vPlayBtn.textContent = demoVideo.paused ? '▶ 재생' : '❚❚ 일시정지';
    }

    if (demoVideo) {
      demoVideo.addEventListener('timeupdate', syncVideoUI);
      demoVideo.addEventListener('loadedmetadata', syncVideoUI);
      demoVideo.addEventListener('play', syncVideoUI);
      demoVideo.addEventListener('pause', syncVideoUI);
    }
    vPlayBtn?.addEventListener('click', () => {
      if (!demoVideo) return;
      if (demoVideo.paused) demoVideo.play().catch(() => {});
      else demoVideo.pause();
    });
    vSeek?.addEventListener('input', () => {
      if (!demoVideo) return;
      demoVideo.currentTime = Number(vSeek.value);
      syncVideoUI();
    });
    tourTabs.forEach((btn, k) => {
      btn.addEventListener('click', () => {
        if (!demoVideo || !chapters[k]) return;
        demoVideo.currentTime = chapters[k].time;
        demoVideo.play().catch(() => {});
        syncVideoUI();
      });
    });
    byId('s-tour')?.addEventListener('enter', (e) => {
      if (!demoVideo) return;
      if (e.detail.entered) demoVideo.currentTime = 0;
      demoVideo.play().catch(() => {});
      syncVideoUI();
    });
    byId('s-tour')?.addEventListener('leave', () => {
      demoVideo?.pause();
    });

    // 8. 마무리 장 (11장): 깔끔한 토스 블루 꽃가루 1회
    let confettiPlayed = false;
    byId('s-end')?.addEventListener('enter', (e) => {
      if (!e.detail.entered || confettiPlayed || reduced) return;
      confettiPlayed = true;
      const box = document.createElement('div');
      box.className = 'confetti';
      document.body.append(box);
      const pal = ['#3182f6', '#60a5fa', '#93c5fd', '#dbeafe', '#03b26c'];
      for (let i = 0; i < 80; i++) {
        const c = document.createElement('i');
        c.style.left = (Math.random() * 100) + 'vw';
        c.style.background = pal[i % pal.length];
        box.append(c);
        c.animate(
          [{ transform: 'translate(0,0) rotate(0deg)' }, { transform: `translate(${(Math.random() - 0.5) * 220}px, 108vh) rotate(${(Math.random() - 0.5) * 900}deg)` }],
          { duration: 2200 + Math.random() * 1400, delay: Math.random() * 450, easing: 'cubic-bezier(.2,.6,.4,1)', fill: 'forwards' }
        );
      }
      setTimeout(() => box.remove(), 4200);
    });

    // 9. 직접 조작 안내 칩 & D키 자동 시연 유령 커서
    const ghost = document.createElement('div');
    ghost.className = 'g-cursor';
    ghost.innerHTML = '<svg width="34" height="34" viewBox="0 0 24 24"><path d="M4 2l16 9-7 1.6L9.8 20z" fill="#191f28" stroke="#fff" stroke-width="1.6" stroke-linejoin="round"/></svg>';
    let gRun = 0;
    const wait = (ms, run) => new Promise((ok, no) => setTimeout(() => (run === gRun ? ok() : no()), ms));
    const posIn = (sl, el, fx = 0.5, fy = 0.5) => {
      const a = sl.getBoundingClientRect(), b = el.getBoundingClientRect(), k = a.width / sl.offsetWidth;
      return [(b.left - a.left + b.width * fx) / k, (b.top - a.top + b.height * fy) / k];
    };
    const gMove = (sl, el, fx, fy) => {
      const [x, y] = posIn(sl, el, fx, fy);
      ghost.style.transform = `translate(${x}px, ${y}px)`;
    };
    const gClick = async (sl, el, run) => {
      if (!el) return;
      gMove(sl, el);
      await wait(680, run);
      if (!reduced) ghost.animate([{ scale: 1 }, { scale: 0.8 }, { scale: 1 }], { duration: 200 });
      el.click();
      await wait(750, run);
    };
    const gDrag = async (sl, input, targets, run) => {
      if (!input) return;
      const frac = () => (input.value - input.min) / (input.max - input.min);
      gMove(sl, input, frac());
      await wait(650, run);
      ghost.classList.add('drag');
      for (const to of targets) {
        const from = Number(input.value), t0 = performance.now();
        while (true) {
          const q = Math.min(1, (performance.now() - t0) / 800);
          const stepVal = Number(input.step || 1);
          const raw = from + (to - from) * (1 - Math.pow(1 - q, 3));
          input.value = Math.round(raw / stepVal) * stepVal;
          input.dispatchEvent(new Event('input'));
          gMove(sl, input, frac());
          if (q === 1) break;
          await wait(16, run);
        }
        await wait(500, run);
      }
      ghost.classList.remove('drag');
    };

    const TRIES = [
      {
        sl: byId('s-diff1'),
        ring: byId('face-viewport'),
        zone: byId('s-diff1'),
        label: '와이프 드래그 & 우측 4축 버튼 조합 체험',
        below: true,
        demo: async (sl, run) => {
          await gDrag(sl, byId('wipe-range'), [82, 16, 50], run);
          await gClick(sl, document.querySelector('.axis-group[data-axis="0"] .axis-btn[data-val="O"]'), run);
          await gClick(sl, document.querySelector('.axis-group[data-axis="2"] .axis-btn[data-val="N"]'), run);
          await gClick(sl, document.querySelector('.axis-group[data-axis="0"] .axis-btn[data-val="D"]'), run);
        },
      },
      {
        sl: byId('s-arch'),
        ring: document.querySelector('.node3d.n-ai'),
        zone: byId('s-arch'),
        label: '3D 스택 노드 및 경로 버튼 클릭',
        below: true,
        demo: async (sl, run) => {
          await gClick(sl, document.querySelector('.node3d[data-node="ai"]'), run);
          await gClick(sl, document.querySelector('#arch-modes .arch-mode-btn[data-flow="fast"]'), run);
          await gClick(sl, document.querySelector('#arch-modes .arch-mode-btn[data-flow="all"]'), run);
        },
      },
      {
        sl: byId('s-biz2'),
        ring: byId('sim-mau')?.parentElement,
        zone: byId('sim-panel'),
        label: 'MAU 슬라이더로 손익·EXIT 시뮬레이션',
        below: false,
        demo: async (sl, run) => {
          await gDrag(sl, byId('sim-mau'), [35000, 15000], run);
        },
      },
    ];

    TRIES.forEach((t) => {
      if (!t.sl || !t.ring || !t.zone) return;
      let armed = false, touched = false, idle, running = false;
      const chip = document.createElement('div');
      chip.className = 'try-chip';
      chip.textContent = t.label;
      const off = () => { clearTimeout(idle); chip.remove(); t.ring.classList.remove('try-ring'); };
      const stop = () => { off(); gRun++; running = false; ghost.classList.remove('on', 'drag'); ghost.remove(); };
      const play = async () => {
        if (running || !t.sl.classList.contains('active')) return;
        off(); running = true;
        const run = ++gRun;
        const [sx, sy] = posIn(t.sl, t.ring, 0.5, 1.2);
        ghost.classList.add('drag');
        ghost.style.transform = `translate(${sx}px, ${sy}px)`;
        t.sl.append(ghost);
        void ghost.offsetWidth;
        ghost.classList.remove('drag');
        ghost.classList.add('on');
        try {
          await t.demo(t.sl, run);
          await wait(450, run);
          ghost.classList.remove('on');
        } catch (_) {}
        running = false;
      };
      const rearm = () => {
        clearTimeout(idle);
        if (armed && !touched && !reduced) idle = setTimeout(play, 6500);
      };
      t.zone.addEventListener('pointerdown', () => { touched = true; stop(); });
      t.sl.addEventListener('pointermove', () => { if (running) stop(); else rearm(); });
      t.sl.addEventListener('demo', () => { touched = false; play(); });
      t.sl.addEventListener('enter', (e) => {
        if (e.detail.entered) { armed = false; touched = false; }
        if (armed || touched) return;
        armed = true;
        setTimeout(() => {
          if (!armed || touched || !t.sl.classList.contains('active')) return;
          const [x, y] = posIn(t.sl, t.ring, 0.5, t.below ? 1 : 0);
          chip.classList.toggle('below', !!t.below);
          chip.style.left = x + 'px';
          chip.style.top = y + 'px';
          t.sl.append(chip);
          t.ring.classList.add('try-ring');
          rearm();
        }, 1200);
      });
      t.sl.addEventListener('leave', () => { armed = false; stop(); });
    });
  }

  // 초기 해시 위치 렌더링
  const initHash = Number(location.hash.slice(1)) - 1;
  render(Number.isInteger(initHash) && initHash >= 0 ? initHash : 0, 0, 'remote');
  addEventListener('hashchange', () => {
    const h = Number(location.hash.slice(1)) - 1;
    if (h !== cur && h >= 0) render(h, 0);
  });
})();
