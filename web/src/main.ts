import {
  loadIndex,
  loadMap,
  loadTeamMap,
  type DataRoot,
  type Habit,
  type IndexData,
  type MapData,
  type OperatorSummary,
  type RecommendationItem,
  type TeamEntry,
  type TeamMapData,
  type ValidationGroup,
} from "./data";
import {
  escapeHtml,
  featureLabel,
  formatHeldMatch,
  formatKn,
  formatPercent,
  formatPp,
  formatTime,
  isBelowRoundThreshold,
} from "./format";
import { drawMap, type MapHighlight } from "./map";
import { parseUrlState, serializeUrlState, type AppState, type TabId } from "./state";
import "./style.css";

const mount = document.querySelector<HTMLDivElement>("#app");

if (mount) {
  const search = new URLSearchParams(window.location.search);
  const dataRoot: DataRoot = search.get("data") === "fake" ? "data-fake" : "data";
  let index: IndexData | null = null;
  let teamData: TeamMapData | null = null;
  let mapData: MapData | null = null;
  let state: AppState | null = null;
  let selectedRecommendation: RecommendationItem | null = null;
  let selectedHabit: Habit | null = null;
  let watchPanelOpen = false;
  let watchPanelLocation: "today" | "list" | "" = "";
  let operatorLayerActive = false;
  let requestNumber = 0;
  let resizeObserver: ResizeObserver | null = null;

  const allTeams = (): TeamEntry[] => index ? [...index.groups.vct, ...index.groups.gc] : [];
  const keyForItem = (item: RecommendationItem): string => `${item.feature}|${item.title}`;
  const keyForHabit = (habit: Habit): string => `habit|${habit.player}|${habit.zone}`;

  const updateUrl = (push = true): void => {
    if (!state) return;
    const url = `${window.location.pathname}${serializeUrlState(state, window.location.search)}${window.location.hash}`;
    if (push) window.history.pushState(null, "", url);
    else window.history.replaceState(null, "", url);
  };

  const visibleTeam = (): TeamEntry | undefined => allTeams().find((entry) => entry.slug === state?.team);

  const teamSelect = (): string => {
    const groups = [
      ["vct", "VCT"],
      ["gc", "Game Changers"],
    ] as const;
    return `<select name="team" aria-label="Team">${groups.map(([group, label]) => {
      const entries = index?.groups[group] ?? [];
      return `<optgroup label="${label}">${entries.map((entry) => `<option value="${escapeHtml(entry.slug)}" ${entry.slug === state?.team ? "selected" : ""}>${escapeHtml(entry.team)}</option>`).join("")}</optgroup>`;
    }).join("")}</select>`;
  };

  const validationTable = (group: ValidationGroup): string => {
    const labels: Record<string, string> = {
      a20: "Attack plan (0:20, descriptive)",
      a40: "Attack plan (0:40)",
      b: "First duel location",
      bop: "Operator first spot",
      c: "Utility",
      d: "Other candidate",
      e: "Retake delay MAE",
      f: "Weak spots",
      habits_strong: "Opponent habits (Strong)",
    };
    const features = group.features ?? {};
    return `<table class="validation-table"><thead><tr><th>Measurement</th><th>Model</th><th>League</th><th>95% difference interval</th><th>n</th><th>Status</th></tr></thead><tbody>${Object.entries(labels).map(([key, label]) => {
      const metric = key === "habits_strong" ? group.habits_strong : features[key] ?? group[key as keyof ValidationGroup];
      if (!metric || Array.isArray(metric) || typeof metric !== "object" || !("difference_interval" in metric)) return "";
      const interval = metric.difference_interval ?? [null, null];
      const formatValue = (value: number | null): string => key === "e" && value !== null ? value.toFixed(2) : formatPercent(value, 1);
      const passed = key === "habits_strong" ? group.habits_strong?.passed === true : (group.passed ?? []).includes(key);
      return `<tr><td>${label}</td><td>${formatValue(metric.model_rate)}</td><td>${formatValue(metric.baseline_rate)}</td><td>[${formatValue(interval[0])}, ${formatValue(interval[1])}]</td><td>${metric.n}</td><td>${passed ? "Passed" : "Not passed"}</td></tr>`;
    }).join("")}</tbody></table>`;
  };

  const aboutDialog = (): string => `<dialog id="about-dialog" aria-labelledby="about-title">
    <div class="dialog-head"><h2 id="about-title">About the numbers</h2><button class="quiet-button" data-action="close-about" aria-label="Close dialog">Close</button></div>
    <p class="dialog-intro">Held-out validation compares each model with the league baseline. Rates are shown as percentages; retake delay is measured as mean absolute error.</p>
    ${index ? `<section><h3>VCT</h3>${validationTable(index.validation.vct)}</section><section><h3>Game Changers</h3>${validationTable(index.validation.gc)}</section>` : ""}
    ${index?.method?.length ? `<section><h3>Method</h3><ul>${index.method.map((line) => `<li>${escapeHtml(line)}</li>`).join("")}</ul></section>` : ""}
    <p class="not-built">Not built: ${escapeHtml((index?.validation.vct.not_built ?? []).join(", ") || "none listed")}.</p>
    <p>Match data is the official GRID esports data provided for this hackathon and is shown only as aggregates. Raw data is not included in this repository or the app; it can be loaded from the GRID starter repository through STL_DATA_DIR.</p>
    <p>Callout names and the minimap coordinate transform come from the community API valorant-api.com, which is not affiliated with Riot Games.</p>
    <p>The MIT License in LICENSE covers this code only, not GRID data.</p>
    <p>This project isn't endorsed by Riot Games and doesn't reflect the views or opinions of Riot Games or anyone officially involved in producing or managing Riot Games properties. Riot Games, and all associated properties are trademarks or registered trademarks of Riot Games, Inc.</p>
  </dialog>`;

  const rateBar = (rate: number, leagueRate: number): string => {
    const width = Math.min(100, Math.max(0, rate * 100));
    const league = Math.min(100, Math.max(0, leagueRate * 100));
    return `<div class="rate-track" aria-label="${formatPercent(rate)} compared with league ${formatPercent(leagueRate)}"><span class="rate-fill" style="width:${width}%"></span><i class="league-marker" style="left:${league}%"></i></div>`;
  };

  const operatorSection = (operator?: OperatorSummary): string => {
    if (!operator) return "";
    const defence = operator.defence_rounds;
    const holders = operator.holders.map((holder) => `<li>${escapeHtml(holder.player)} (${escapeHtml(featureLabel(holder.agent))}) · ${holder.rounds} rounds · ${Math.round(holder.share * 100)}% of Operator rounds</li>`).join("");
    const spots = ["t10", "t15", "t30"].map((window) => {
      const entries = operator.position_windows[window]?.top_spots ?? [];
      return `<li>${window}: ${entries.map((spot) => `${escapeHtml(spot.name)} ${spot.k}/${spot.n}`).join(", ") || "no samples"}</li>`;
    }).join("");
    const forward = Object.entries(operator.forward).map(([window, value]) => `<li>${window.replace("_", "–")} forward ${value.k}/${value.n}</li>`).join("");
    const changes = Object.entries(operator.holder_changes).map(([kind, value]) => `<li>${kind.replaceAll("_", " ")} ${value.k}/${value.n}</li>`).join("");
    const layerKey = state?.t === "0-20" ? "0_20" : "20_40";
    return `<section class="operator-summary" aria-label="Operator setup summary">
      <h3>Operator setups</h3>
      <p>Operator holder in ${defence.operator_k}/${defence.operator_n} defence rounds.</p>
      <ul>${holders || "<li>No Operator holders observed.</li>"}</ul>
      <p>Holder positions</p><ul>${spots}</ul>
      <p>Forward vs back</p><ul>${forward}</ul>
      <p>Holder changes</p><ul>${changes}</ul>
      <button class="text-button" data-action="operator-layer">${operatorLayerActive ? "Hide" : "Show"} ${layerKey.replace("_", "–")} Operator map layer</button>
      <p class="method-note">${escapeHtml(operator.note)}</p>
    </section>`;
  };

  const todayCard = (item: RecommendationItem): string => {
    const itemKey = keyForItem(item);
    const selected = state?.item === itemKey ? " selected" : "";
    return `<article class="today-card${selected}">
      <span class="feature-tag">${escapeHtml(featureLabel(item.feature))}</span>
      <button class="line-button today-line" data-action="select-item" data-item="${escapeHtml(itemKey)}">${escapeHtml(item.headline ?? item.title)}</button>
      <div class="today-metric"><strong>${escapeHtml(item.stat ?? formatKn(item.k, item.n))}</strong><span>${escapeHtml(item.side === "their_attack" ? "Their attack" : "Their defence")}</span></div>
      ${item.plan ? `<p class="recommendation-plan">${escapeHtml(item.plan)}</p>` : ""}
      ${item.detail ? `<p class="recommendation-detail">${escapeHtml(item.detail)}</p>` : ""}
      ${rateBar(item.rate, item.league_rate)}
      <button class="outline-button" data-action="watch" data-item="${escapeHtml(itemKey)}">Rounds to watch</button>
    </article>`;
  };

  const recommendationList = (items: RecommendationItem[], summary = "", note = ""): string => {
    if (!items.length) {
      return `${note ? `<p class="conclusion descriptive-note">${escapeHtml(note)}</p>` : ""}${summary ? `<p class="conclusion">${escapeHtml(summary)}</p>` : ""}`;
    }
    const first = items[0];
    return `${note ? `<p class="conclusion descriptive-note">${escapeHtml(note)}</p>` : ""}${summary ? `<p class="conclusion">${escapeHtml(summary)}</p>` : `<p class="conclusion">${escapeHtml(first.detail ?? first.line)}</p>`}<div class="recommendation-list">${items.map((item) => {
      const itemKey = keyForItem(item);
      const selected = state?.item === itemKey ? " selected" : "";
      return `<article class="recommendation-row${selected}">
        <button class="line-button item-line" data-action="select-item" data-item="${escapeHtml(itemKey)}">${escapeHtml(item.headline ?? item.title)}</button>
        <div class="row-stats"><strong>${escapeHtml(item.stat ?? formatKn(item.k, item.n))}</strong><span>${escapeHtml(item.side === "their_attack" ? "Their attack" : "Their defence")}</span>${item.validated === false ? "<span class=\"secondary-label\">Secondary · not validated</span>" : ""}</div>
        ${item.plan ? `<p class="recommendation-plan">${escapeHtml(item.plan)}</p>` : ""}
        <p class="recommendation-detail">${escapeHtml(item.detail ?? item.line)}</p>
        ${rateBar(item.rate, item.league_rate)}
        <button class="text-button" data-action="watch" data-item="${escapeHtml(itemKey)}">Rounds to watch</button>
        ${watchPanel(item, "list")}
      </article>`;
    }).join("")}</div>`;
  };

  const habitSection = (data: TeamMapData): string => {
    const habits = data.habits ?? [];
    const top = habits[0];
    const conclusion = top
      ? `${top.player} (${top.agent.toLowerCase() === "kay/o" ? "KAY/O" : featureLabel(top.agent)}) most often held ${top.zone} in ${formatKn(top.k, top.n)} rounds.`
      : "No ranked opponent habits for this selection.";
    const habitRows = habits.map((habit) => {
      const key = keyForHabit(habit);
      const selected = state?.item === key ? " selected" : "";
      const status = habit.label === "Strong" ? "strong" : habit.label === "Lean" ? "lean" : "changing";
      const agent = habit.agent.toLowerCase() === "kay/o" ? "KAY/O" : featureLabel(habit.agent);
      return `<article class="habit-row${selected}">
        <button class="line-button habit-select" data-action="select-item" data-item="${escapeHtml(key)}"><strong>${escapeHtml(habit.player)}</strong> <span>(${escapeHtml(agent)}) · ${escapeHtml(habit.zone)}</span></button>
        <span>${formatKn(habit.k, habit.n)}</span><span class="status-chip ${status}">${escapeHtml(habit.label)}</span>
        <span>vs league ${formatPp(habit.vs_league_pp)}</span><span>${formatHeldMatch(habit.held_k, habit.held_n)}</span>
      </article>`;
    }).join("");
    const cards: (Habit | null)[] = habits.slice(0, 5);
    while (cards.length < 5) cards.push(null);
    return `<p class="conclusion">${escapeHtml(conclusion)}</p>
      <div class="habit-list">${habitRows || `<p class="empty-state">No ranked habits for this selection.</p>`}</div>
      <h3 class="player-cards-title">Player cards</h3>
      <div class="player-cards">${cards.map((card) => {
        if (!card) return `<article class="player-card muted"><strong>Player card</strong><span>Not available</span></article>`;
        const notEnough = isBelowRoundThreshold(card.n);
        const changing = card.share < 0.55;
        const agent = card.agent.toLowerCase() === "kay/o" ? "KAY/O" : featureLabel(card.agent);
        return `<article class="player-card${notEnough ? " muted" : ""}">
          <strong>${escapeHtml(card.player)}</strong><span>${escapeHtml(agent)} · ${escapeHtml(card.zone)}</span>
          <span>${formatKn(card.k, card.n)} · ${formatPercent(card.share)} share${notEnough ? " · Not enough rounds" : ""}</span>
          ${changing ? `<span class="changes-often">Changes often</span>` : ""}
        </article>`;
      }).join("")}</div>`;
  };

  const watchPanel = (item: RecommendationItem, location: "today" | "list"): string => {
    if (!watchPanelOpen || watchPanelLocation !== location || state?.item !== keyForItem(item)) return "";
    const rows = item.watch ?? [];
    return `<section class="watch-panel" aria-labelledby="watch-title">
      <div class="watch-head"><h2 id="watch-title">Rounds to watch</h2><button class="text-button" data-action="close-watch">Close</button></div>
      ${rows.length ? `<div class="watch-list">${rows.slice(0, 12).map((round) => {
        const note = round.note.trim().replace(/[.!?]+$/, "");
        const showNote = note && !item.line.toLocaleLowerCase().includes(note.toLocaleLowerCase());
        const eventDate = [round.event, round.date].filter(Boolean).join(" · ");
        return `<article class="watch-row">
          <div class="watch-row-main"><span>Map&nbsp;${round.map_number}</span><span aria-hidden="true">&nbsp;·&nbsp;</span><span>Round&nbsp;${round.round_number}</span><span aria-hidden="true">&nbsp;·&nbsp;</span><span>${formatTime(round.t)}</span></div>
          <p class="watch-row-meta">${escapeHtml(eventDate)}</p>
          ${showNote ? `<p class="watch-row-note">${escapeHtml(note)}</p>` : ""}
        </article>`;
      }).join("")}</div>` : `<p class="empty-state">No round references are available for this item.</p>`}
    </section>`;
  };

  const drawSelectedMap = (): void => {
    resizeObserver?.disconnect();
    const canvas = mount?.querySelector<HTMLCanvasElement>("#map-canvas");
    if (!canvas || !mapData) return;
    let highlight: MapHighlight | undefined;
    if (selectedRecommendation) {
      highlight = { feature: selectedRecommendation.feature, text: `${selectedRecommendation.headline ?? selectedRecommendation.title} ${selectedRecommendation.line}`, site: selectedRecommendation.site, layer: selectedRecommendation.layer };
    } else if (selectedHabit) {
      highlight = { feature: "habit", zone: selectedHabit.zone, text: `${selectedHabit.player} ${selectedHabit.zone}` };
    } else if (operatorLayerActive && teamData?.operator?.layers) {
      const layerKey = state?.t === "0-20" ? "0_20" : "20_40";
      highlight = { feature: "operator", text: "Operator holder positions", layer: teamData.operator.layers[layerKey] };
    }
    drawMap(canvas, mapData, highlight);
    resizeObserver = new ResizeObserver(() => drawMap(canvas, mapData!, highlight));
    resizeObserver.observe(canvas);
  };

  const render = (): void => {
    if (!mount || !index || !teamData || !mapData || !state) return;
    const team = visibleTeam();
    const maps = team?.maps ?? [];
    const attackItems = state.t === "0-20" ? [] : teamData.attack_plan;
    const lists: Record<TabId, RecommendationItem[]> = {
      attack_plan: attackItems,
      utility: teamData.utility,
      weak_spots: teamData.weak_spots,
      habits: [],
    };
    const today = teamData.today.slice(0, 3);
    const todayPanelItem = today.find((item) => keyForItem(item) === state?.item);
    const tabs: [TabId, string][] = [
      ["attack_plan", "Attack plan"],
      ["utility", "Utility to clear"],
      ["weak_spots", "Weak spots"],
      ["habits", "Opponent habits"],
    ];
    const activeTab = tabs.find(([id]) => id === state?.tab)?.[1] ?? "Attack plan";
    const isHabits = state.tab === "habits";
    const mainList = lists[state.tab];
    const currentItemKey = state.item;
    selectedRecommendation = [
      ...teamData.today,
      ...teamData.attack_plan,
      ...teamData.utility,
      ...teamData.weak_spots,
      ...(teamData.habit_items ?? []),
    ].find((item) => keyForItem(item) === currentItemKey) ?? null;
    selectedHabit = teamData.habits.find((habit) => keyForHabit(habit) === currentItemKey) ?? null;

    if (currentItemKey && !selectedRecommendation && !selectedHabit) {
      state.item = "";
      state.notice = [state.notice, "Invalid item; selection cleared."].filter(Boolean).join(" ");
      watchPanelOpen = false;
      watchPanelLocation = "";
      updateUrl(false);
    }

    mount.innerHTML = `<header class="topbar">
      <div class="brand"><span class="brand-mark">C9</span><strong>Opponent scouting</strong></div>
      <div class="controls">
        <label><span>Team</span>${teamSelect()}</label>
        <label><span>Map</span><select name="map" aria-label="Map">${maps.map((entry) => `<option value="${escapeHtml(entry.map)}" ${entry.map === state?.map ? "selected" : ""}>${escapeHtml(entry.map.replace(/[_-]+/g, " ").replace(/\b\w/g, (letter) => letter.toUpperCase()))}</option>`).join("")}</select></label>
        <label><span>Time</span><select name="t" aria-label="Time window"><option value="0-20" ${state.t === "0-20" ? "selected" : ""}>0–20 s</option><option value="20-40" ${state.t === "20-40" ? "selected" : ""}>20–40 s</option></select></label>
      </div>
      <button class="about-link" data-action="about">About the numbers</button>
    </header>
    ${state.notice ? `<p class="notice" role="status">${escapeHtml(state.notice)}</p>` : ""}
    <main>
      ${today.length ? `<section class="today-section" aria-labelledby="today-title">
        <div class="section-heading"><div><p class="eyebrow">${escapeHtml(teamData.team)} · ${escapeHtml(teamData.map.replace(/[_-]+/g, " ").replace(/\b\w/g, (letter) => letter.toUpperCase()))}</p><h1 id="today-title">Use today</h1></div><span class="sample-count">${teamData.def_rounds} defence rounds</span></div>
        <div class="today-grid">${today.map((item) => todayCard(item)).join("")}</div>
        ${todayPanelItem ? watchPanel(todayPanelItem, "today") : ""}
      </section>` : ""}
      <section class="workspace" aria-label="Opponent analysis">
        <div class="map-panel panel">
          <div class="panel-heading"><h2>${escapeHtml(teamData.map.replace(/[_-]+/g, " ").replace(/\b\w/g, (letter) => letter.toUpperCase()))}</h2><span>Defence tendencies</span></div>
          <canvas id="map-canvas" aria-label="Map density with sites and zones" role="img"></canvas>
          <p class="map-caption">${operatorLayerActive ? "Operator holder positions" : "Aggregated player density"} · ${mapData.cells.length.toLocaleString("en-US")} occupied cells</p>
          ${operatorSection(teamData.operator)}
        </div>
        <section class="detail-panel panel" aria-label="Recommendation details">
          <nav class="tabs" aria-label="Analysis tabs">${tabs.map(([id, label]) => `<button class="tab-button${id === state?.tab ? " active" : ""}" data-action="tab" data-tab="${id}" aria-current="${id === state?.tab ? "page" : "false"}">${label}</button>`).join("")}</nav>
          <div class="tab-content"><h2 class="visually-hidden">${activeTab}</h2>${isHabits ? habitSection(teamData) : recommendationList(
            mainList,
            state.tab === "attack_plan" ? teamData.attack_plan_summary ?? "" : state.tab === "utility" ? teamData.utility_summary ?? "" : teamData.weak_spots_summary ?? "",
            state.tab === "attack_plan" && state.t === "0-20" ? teamData.attack_plan_t20_note ?? "" : "",
          )}</div>
        </section>
      </section>
    </main>
    <footer>GRID official esports data, aggregated · callouts: valorant-api.com · Not endorsed by Riot Games</footer>
    ${aboutDialog()}`;
    drawSelectedMap();
    if (watchPanelOpen) mount.querySelector<HTMLElement>(".watch-panel")?.scrollIntoView({ block: "nearest" });
  };

  const loadView = async (): Promise<void> => {
    if (!mount || !index || !state) return;
    const currentRequest = ++requestNumber;
    mount.innerHTML = `<main class="loading-state"><p>Loading opponent data…</p></main>`;
    try {
      const team = visibleTeam();
      if (!team || !state.map) throw new Error("No team map is available");
      const [nextTeam, nextMap] = await Promise.all([
        loadTeamMap(dataRoot, team.slug, state.map),
        loadMap(dataRoot, state.map),
      ]);
      if (currentRequest !== requestNumber) return;
      teamData = nextTeam;
      mapData = nextMap;
      if (state.item) {
        const allItems = [...nextTeam.today, ...nextTeam.attack_plan, ...nextTeam.utility, ...nextTeam.weak_spots, ...(nextTeam.habit_items ?? [])];
        const validItem = allItems.some((item) => keyForItem(item) === state?.item)
          || nextTeam.habits.some((habit) => keyForHabit(habit) === state?.item);
        if (!validItem) {
          state.item = "";
          state.notice = [state.notice, "Invalid item; selection cleared."].filter(Boolean).join(" ");
          watchPanelOpen = false;
          updateUrl(false);
        } else {
          watchPanelOpen = allItems.some((item) => keyForItem(item) === state?.item);
          if (watchPanelOpen && !watchPanelLocation) watchPanelLocation = "list";
        }
      }
      render();
    } catch {
      if (currentRequest !== requestNumber || !mount) return;
      mount.innerHTML = `<main class="error-state"><h1>Couldn't load data</h1><p>Check that the aggregate export is available, then try again.</p><button class="outline-button" data-action="retry">Retry</button></main>`;
    }
  };

  const initialize = async (): Promise<void> => {
    try {
      index = await loadIndex(dataRoot);
      state = parseUrlState(window.location.search, index);
      updateUrl(false);
      await loadView();
    } catch {
      if (mount) {
        mount.innerHTML = `<main class="error-state"><h1>Couldn't load data</h1><p>The index could not be loaded.</p><button class="outline-button" data-action="retry">Retry</button></main>`;
      }
    }
  };

  mount.addEventListener("change", (event) => {
    if (!state || !index) return;
    const target = event.target;
    if (!(target instanceof HTMLSelectElement)) return;
    state.notice = "";
    if (target.name === "team") {
      const nextTeam = allTeams().find((entry) => entry.slug === target.value);
      if (!nextTeam) return;
      state.team = nextTeam.slug;
      state.map = nextTeam.maps[0]?.map ?? "";
      state.item = "";
      watchPanelOpen = false;
      watchPanelLocation = "";
      updateUrl();
      void loadView();
    } else if (target.name === "map") {
      state.map = target.value;
      state.item = "";
      watchPanelOpen = false;
      watchPanelLocation = "";
      updateUrl();
      void loadView();
    } else if (target.name === "t" && (target.value === "0-20" || target.value === "20-40")) {
      state.t = target.value;
      state.item = "";
      watchPanelOpen = false;
      watchPanelLocation = "";
      updateUrl();
      render();
    }
  });

  mount.addEventListener("click", (event) => {
    if (!state) return;
    const target = event.target;
    if (!(target instanceof Element)) return;
    const button = target.closest<HTMLElement>("[data-action]");
    if (!button) return;
    const action = button.dataset.action;
    if (action === "about") {
      mount.querySelector<HTMLDialogElement>("#about-dialog")?.showModal();
    } else if (action === "close-about") {
      mount.querySelector<HTMLDialogElement>("#about-dialog")?.close();
    } else if (action === "retry") {
      if (index && state) void loadView();
      else void initialize();
    } else if (action === "tab") {
      const tab = button.dataset.tab as TabId | undefined;
      if (tab) {
        state.tab = tab;
        state.item = "";
        state.notice = "";
        watchPanelOpen = false;
        watchPanelLocation = "";
        updateUrl();
        render();
      }
    } else if (action === "select-item") {
      state.item = button.dataset.item ?? "";
      state.notice = "";
      watchPanelOpen = false;
      watchPanelLocation = "";
      updateUrl();
      render();
    } else if (action === "watch") {
      state.item = button.dataset.item ?? "";
      state.notice = "";
      watchPanelOpen = true;
      watchPanelLocation = button.closest(".today-card") ? "today" : "list";
      updateUrl();
      render();
    } else if (action === "close-watch") {
      watchPanelOpen = false;
      watchPanelLocation = "";
      render();
    } else if (action === "operator-layer") {
      operatorLayerActive = !operatorLayerActive;
      state.item = "";
      render();
    }
  });

  window.addEventListener("popstate", () => {
    if (!index) return;
    state = parseUrlState(window.location.search, index);
    watchPanelOpen = Boolean(state.item);
    watchPanelLocation = watchPanelOpen ? "list" : "";
    void loadView();
  });

  void initialize();
}