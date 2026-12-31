(() => {
  const groups = [
    {
      id: "adjective",
      title: "形容词后缀",
      label: "形容词",
      items: [
        ["-ic / -ical", "带着这类特质的、属于这一类的", ["type → typical：属于这个 type 样板的", "history → historical：和历史这一类挂钩的"]],
        ["-ive / -tive / -ative", "常把动词变成形容词，表示有某种作用、能力或倾向。词干以 t 结尾时，常能看到 -tive。", ["protect → protective：保护 → 起保护作用的", "act → active：行动 → 活跃的", "create → creative：创造 → 有创造力的", "inform → informative：告知 → 信息丰富的"]],
        ["-al", "与……有关的", ["nature → natural：自然 → 自然的", "culture → cultural：文化 → 文化的"]],
        ["-y", "具有某种特点或充满某物的", ["cloud → cloudy：云 → 多云的", "noise → noisy：噪声 → 嘈杂的"]],
        ["-ish", "有点……的，或像……的", ["green → greenish：绿色的 → 略带绿色的", "child → childish：孩子 → 幼稚的"]],
        ["-ful", "里面装着很多、满满是……", ["care → careful：心里装着很多小心"]],
        ["-less", "拿掉、没有……", ["care → careless：没有小心"]],
        ["-ous", "持续散发这种气质、充满（偏强烈）", ["danger → dangerous：带着危险气息"]],
        ["-able / -ible", "可以被这样对待、能承受这件事", ["accept → acceptable：能够被接受"]],
      ],
    },
    {
      id: "adverb",
      title: "副词后缀",
      label: "副词",
      items: [
        ["-ly", "以这种样子、用这种方式去做", ["quick → quickly：以“快”的方式行动", "typical → typically：以典型的状态"]],
      ],
    },
    {
      id: "verb",
      title: "动词后缀",
      label: "动词",
      items: [
        ["-ize / -ise", "使……化，或使具有某种性质", ["modern → modernize / modernise：现代的 → 使现代化"]],
        ["-en", "使……变得，或逐渐变得", ["wide → widen：宽的 → 拓宽", "dark → darken：暗的 → 变暗"]],
        ["-ify", "使它变成这个样子", ["simple → simplify：使之变简单", "type → typify：使之成为典型代表"]],
        ["-ate", "触发这个过程、使之发生", ["origin → originate：产生起源"]],
      ],
    },
    {
      id: "participle",
      title: "动作变化后缀",
      label: "动作",
      items: [
        ["-ed", "动作已经发生、落定，或留下了这种状态", ["walk → walked：走路这件事已经发生", "tire → tired：自己感到疲惫", "bore → bored：自己觉得无聊"]],
        ["-ing", "动作正在进行、画面还在流动", ["run → running：正在跑", "excite → exciting：让人感到兴奋", "bore → boring：让人觉得无聊"]],
      ],
    },
    {
      id: "noun",
      title: "名词后缀",
      label: "名词",
      items: [
        ["-tion / -ation", "常把动词变成名词，表示动作、过程或结果。-tion 常读 /ʃən/。", ["protect → protection：保护行为。a protective coat 是防护外套，offer protection 是提供保护。", "create → creation：创造、创作成果", "inform → information：信息"]],
        ["-sion / -ssion", "也常把动词变成名词。留意词干的拼写变化和读音。", ["decide → decision：决定（-sion 读 /ʒən/）", "expand → expansion：扩张（-sion 读 /ʃən/）", "discuss → discussion：讨论（-ssion 读 /ʃən/）"]],
        ["-ity / -ty", "把性质或状态变成名词", ["active → activity：活跃的 → 活动", "safe → safety：安全的 → 安全"]],
        ["-ance / -ence", "表示行为、状态或性质", ["perform → performance：表演 → 演出", "different → difference：不同的 → 差异"]],
        ["-ism", "表示思想、制度或习惯做法", ["social → socialism：社会的 → 社会主义", "tour → tourism：旅行 → 旅游业"]],
        ["-ment", "动作带来的状态、产物", ["commit → commitment：交付、投入之后形成的承诺"]],
        ["-er / -or / -ist", "专门干这件事的人", ["teach → teacher", "govern → governor", "type → typist"]],
        ["-ess", "表示女性的名词后缀", ["prince → princess：王子 → 公主（去掉词尾 e，再加 -ess）", "host → hostess：主人 → 女主人"]],
        ["-ship", "构成名词，表示关系、身份或品质", ["friend → friendship：朋友 → 友谊", "member → membership：成员 → 会员资格", "sportsman → sportsmanship：运动员 → 体育精神"]],
        ["-ness", "一种抽象状态（形容词固化成一团状态）", ["happy → happiness：快乐的那种状态"]],
        ["-age", "把动作或状态拢成一个结果、一项费用或一类总称", ["pack → package：打包 → 包裹", "marry → marriage：结婚 → 婚姻（保留 a，再加 -age）", "store → storage：储存 → 储藏 / 存储空间", "short → shortage：短的 → 短缺", "bag → baggage：包 → 行李总称（双写 g 再加 -age）", "post → postage：邮寄 → 邮资", "use → usage：使用 → 用法 / 用量"]],
        ["-nomy", "法则、体系或管理方式，常指研究某类规律或做法的学问", ["astro（星）+ -nomy → astronomy：研究星象规律的学问 → 天文学", "auto（自己）+ -nomy → autonomy：自己定规矩、自己管理 → 自治", "eco（家）+ -nomy → economy：管家理财的规矩 → 经济"]],
      ],
    },
  ];

  const suffixHTML = `
    <button type="button" class="suffix-tip-toggle" aria-label="展开后缀小提示" aria-expanded="false" aria-controls="suffixTipPanel" title="Suffixes">Suffix</button>
    <aside class="suffix-tip-panel" id="suffixTipPanel" role="region" aria-labelledby="suffixTipTitle" tabindex="-1" inert>
      <div class="suffix-tip-head">
        <div>
          <h2 id="suffixTipTitle">后缀小提示</h2>
          <p>母语者脑中的直觉画面</p>
        </div>
        <button type="button" class="suffix-tip-close" aria-label="收起后缀小提示">×</button>
      </div>
      <div class="suffix-tip-filters" aria-label="筛选后缀">
        <button type="button" data-suffix-filter="all" aria-pressed="true">全部</button>
        ${groups.map((g) => `<button type="button" data-suffix-filter="${g.id}" aria-pressed="false">${g.label}</button>`).join("")}
      </div>
      <div class="suffix-tip-search">
        <input type="search" data-tip-search placeholder="搜索后缀或例词，如 -age、care" aria-label="搜索后缀" autocomplete="off" spellcheck="false" />
      </div>
      <div class="suffix-tip-body">
        ${groups.map((g) => `
          <section class="suffix-tip-group" data-suffix-group="${g.id}">
            <h3>${g.title}</h3>
            <div class="suffix-tip-grid">
              ${g.items.map(([suffix, image, examples]) => `
                <article class="suffix-tip-card">
                  <h4>${suffix}</h4>
                  <p class="suffix-tip-image">${image}</p>
                  ${examples.map((example) => `<p class="suffix-tip-example">${example}</p>`).join("")}
                </article>`).join("")}
            </div>
          </section>`).join("")}
        <p class="suffix-tip-empty" data-tip-empty hidden>没有找到匹配的后缀，换个关键词试试。</p>
        <p class="suffix-tip-summary">前缀改“方向、正反”；后缀是在<strong>给这个词根贴一个角色标签</strong>：是一类特质？一种方式？一个人？一个动作结果？</p>
      </div>
    </aside>`;

  const sounds = [
    ["单元音 · 长元音", "ɑː 啊～ iː 依～ uː 呜～ ɜː 饿～ ɔː 噢～"],
    ["单元音 · 短元音", "ʌ 啊 ɪ 依 ʊ 呜 ə 饿 ɒ 噢 e 哎(小口) æ 哎(大口)"],
    ["双元音", "eɪ 哎依 aɪ 啊依 ɔɪ 噢依 ɪə 依饿 eə 哎饿 ʊə 呜饿 əʊ 饿呜 aʊ 啊呜"],
    ["爆破音", "p 破 t 特 k 克", "b 播 d 得 ɡ 哥"],
    ["摩擦音", "f 夫(咬唇) s 丝 θ 撕(咬唇) ʃ 师 h 喝", "v 乌(咬唇) z 字 ð 字(咬唇) ʒ 日"],
    ["破擦音", "tʃ 吃 tr 戳 ts 次", "dʒ 知 dr 卓 dz 滋"],
    ["鼻辅音", "m 木 n 呢 ŋ 嗯"],
    ["舌边音", "r 弱 l 乐"],
    ["半元音", "w 我 j 耶"],
  ];

  function soundRow(row, label) {
    const parts = row.split(" ");
    return `<div class="ipa-row">${label ? `<small>${label}</small>` : ""}
      ${parts.map((part, i) => i % 2 ? "" :
        `<span><b>[${part}]</b>${parts[i + 1]}</span>`).join("")}</div>`;
  }

  const ipaHTML = `
    <button type="button" class="suffix-tip-toggle" aria-label="展开英语音标" aria-expanded="false" aria-controls="ipaPanel">IPA</button>
    <aside class="suffix-tip-panel" id="ipaPanel" aria-labelledby="ipaTitle" inert>
      <div class="suffix-tip-head">
        <div><h2 id="ipaTitle">英语48个国际音标汇总</h2>
          <p>中文谐音仅供助记。图中 [θ]、[ð] 标为“咬唇”，实际发音时舌尖轻触上门牙。</p></div>
        <button type="button" class="suffix-tip-close" aria-label="收起英语音标">×</button>
      </div>
      <div class="suffix-tip-filters" aria-label="筛选音标">
        <button type="button" data-suffix-filter="all" aria-pressed="true">全部</button>
        <button type="button" data-suffix-filter="vowel" aria-pressed="false">元音 20</button>
        <button type="button" data-suffix-filter="consonant" aria-pressed="false">辅音 28</button>
      </div>
      <div class="suffix-tip-body">
        ${sounds.map(([name, ...rows], index) => `
          <section class="suffix-tip-group" data-suffix-group="${index < 3 ? "vowel" : "consonant"}">
            <h3>${name}（${rows.join(" ").split(" ").length / 2}个）</h3>
            <div class="suffix-tip-card">${rows.map((row, i) =>
              soundRow(row, rows.length > 1 ? ["清辅音", "浊辅音"][i] : "")).join("")}</div>
          </section>`).join("")}
      </div>
    </aside>`;

  let activeClose;
  mountTip(suffixHTML, "后缀小提示", "suffix-tip");
  mountTip(ipaHTML, "英语音标", "suffix-tip ipa-tip");

  function mountTip(html, title, className) {
    const root = document.createElement("div");
    root.className = className;
    root.innerHTML = html;
    document.body.appendChild(root);

    const toggle = root.querySelector(".suffix-tip-toggle");
    const panel = root.querySelector(".suffix-tip-panel");
    const close = root.querySelector(".suffix-tip-close");
    const body = root.querySelector(".suffix-tip-body");
    let open = false;
    let closeTimer = null;
    let pointerType = "";

    function cancelClose() {
      clearTimeout(closeTimer);
      closeTimer = null;
    }

    const hide = () => setOpen(false);

    function setOpen(next) {
      cancelClose();
      if (next && activeClose !== hide) activeClose?.();
      activeClose = next ? hide : null;
      open = next;
      root.classList.toggle("is-open", open);
      panel.inert = !open;
      toggle.setAttribute("aria-expanded", String(open));
      toggle.setAttribute("aria-label", (open ? "收起" : "展开") + title);
    }

    function dismiss(keyboard) {
      setOpen(false);
      if (keyboard) toggle.focus();
      else if (root.contains(document.activeElement)) document.activeElement.blur();
    }

    root.addEventListener("pointerenter", (e) => {
      if (e.pointerType === "mouse") cancelClose();
    });

    toggle.addEventListener("pointerenter", (e) => {
      if (e.pointerType !== "mouse") return;
      setOpen(true);
    });

    panel.addEventListener("pointerenter", (e) => {
      if (e.pointerType === "mouse") cancelClose();
    });

    function scheduleClose(e) {
      if (e.pointerType !== "mouse") return;
      if (e.relatedTarget instanceof Node && root.contains(e.relatedTarget)) return;
      cancelClose();
      closeTimer = setTimeout(() => {
        if (toggle.matches(":hover") || panel.matches(":hover")) return;
        dismiss(false);
      }, 180);
    }

    toggle.addEventListener("pointerleave", scheduleClose);
    panel.addEventListener("pointerleave", scheduleClose);

    root.addEventListener("pointerdown", (e) => {
      pointerType = e.pointerType;
    });

    toggle.addEventListener("click", (e) => {
      if (e.detail !== 0 && pointerType === "mouse") {
        setOpen(true);
        return;
      }
      if (open) dismiss(e.detail === 0);
      else setOpen(true);
    });
    close.addEventListener("click", (e) => dismiss(e.detail === 0));

    const searchInput = root.querySelector("[data-tip-search]");
    const emptyNode = root.querySelector("[data-tip-empty]");
    const summaryNode = root.querySelector(".suffix-tip-summary");
    let categoryFilter = "all";

    function applyFilters() {
      const query = (searchInput?.value || "").trim().toLowerCase();
      let anyVisible = false;
      root.querySelectorAll("[data-suffix-group]").forEach((group) => {
        const categoryOk = categoryFilter === "all" || group.dataset.suffixGroup === categoryFilter;
        let groupVisible = false;
        group.querySelectorAll(".suffix-tip-card").forEach((card) => {
          const match = !query || card.textContent.toLowerCase().includes(query);
          card.hidden = !match;
          if (match) groupVisible = true;
        });
        group.hidden = !categoryOk || !groupVisible;
        if (!group.hidden) anyVisible = true;
      });
      if (emptyNode) emptyNode.hidden = !(query && !anyVisible);
      if (summaryNode) summaryNode.hidden = Boolean(query);
      body.scrollTop = 0;
    }

    root.querySelectorAll("[data-suffix-filter]").forEach((button) => {
      button.addEventListener("click", () => {
        categoryFilter = button.dataset.suffixFilter;
        root.querySelectorAll("[data-suffix-filter]").forEach((other) => {
          other.setAttribute("aria-pressed", String(other === button));
        });
        applyFilters();
      });
    });

    searchInput?.addEventListener("input", applyFilters);
    searchInput?.addEventListener("keydown", (e) => {
      e.stopPropagation();
      if (e.key === "Escape") {
        e.preventDefault();
        if (searchInput.value) {
          searchInput.value = "";
          applyFilters();
        } else {
          dismiss(false);
        }
      }
    });

    document.addEventListener("click", (e) => {
      if (open && !root.contains(e.target)) setOpen(false);
    });

    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && open) {
        // Let an active hint editor handle its own Escape key.
        if (e.target instanceof Element && e.target.closest("input, textarea, select, [contenteditable='true']")) return;
        e.preventDefault();
        e.stopPropagation();
        dismiss(root.contains(document.activeElement));
        return;
      }
      if (!root.contains(e.target)) return;
      if (e.key === "Shift" || e.key === "Control" || e.ctrlKey || e.metaKey) return;
      if (open || e.code === "Space" || e.key === "Enter") {
        e.stopPropagation();
      }
    }, true);
  }
})();
