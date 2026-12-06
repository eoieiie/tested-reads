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
import { formatDataPeriod, formatGroupCoverage, selectBriefItems } from "./brief";
import {
  escapeHtml,
  featureLabel,
  formatCount,
  formatMatchCoverage,
  formatHeldMatch,
  formatKn,
  formatPercent,
  formatPp,
  formatRecommendationHeadline,
  formatRecommendationRow,
  formatRecommendationStat,
  formatTeamSpecificConclusion,
  formatTeamSpecificTable,
  formatUtilityPlaceboSentence,
  formatTime,
  formatTimedSummary,
  isBelowRoundThreshold,
  partitionRecommendations,
} from "./format";
import { densityColors, densityLegendLabels, densityThresholds, drawMap, type MapHighlight } from "./map";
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
  let activeMapHighlight: MapHighlight | null = null;
  let watchPanelOpen = false;
  let watchPanelLocation: "today" | "list" | "" = "";
  let operatorLayerActive = false;
  let habitView: "players" | "operator" = "players";
  let requestNumber = 0;
  let resizeObserver: ResizeObserver | null = null;

  const allTeams = (): TeamEntry[] => index ? [...index.groups.vct, ...index.groups.gc] : [];
  const keyForItem = (item: RecommendationItem): string => `${item.feature}|${item.title}`;
  const keyForHabit = (habit: Habit): string => `habit|${habit.player}|${habit.zone}`;
  const validationLabels: Record<string, string> = {
    a20: "Attack plan (0:20, descriptive)",
    a40: "Attack plan (0:40)",
    b: "First-duel location",
    bop: "Operator first-duel location",
    c: "Utility",
    d: "Next-round buy",
    e: "Retake timing",
    f: "Weak spots",
    habits_strong: "Opponent habits (Strong)",
  };

  const updateUrl = (push = true): void => {
    if (!state) return;
    const url = `${window.location.pathname}${serializeUrlState(state, window.location.search)}${window.location.hash}`;
    if (push) window.history.pushState(null, "", url);
    else window.history.replaceState(null, "", url);
  };

  const visibleTeam = (): TeamEntry | undefined => allTeams().find((entry) => entry.slug === state?.team);

  const teamSelect = (): string => {
    const teams = allTeams();
    const opponents = [...new Set(index?.cloud9_opponents ?? [])]
      .map((slug) => teams.find((entry) => entry.slug === slug))
      .filter((entry): entry is TeamEntry => Boolean(entry));
    const groups: [string, TeamEntry[]][] = [
      ["Cloud9's opponents", opponents],
      ["VCT", index?.groups.vct ?? []],
      ["Game Changers", index?.groups.gc ?? []],
    ];
    let selectedAdded = false;
    return `<select name="team" aria-label="Team">${groups.map(([label, entries]) => {
      const options = entries.map((entry) => {
        const selected = entry.slug === state?.team && !selectedAdded;
        if (selected) selectedAdded = true;
        const optionLabel = /^\d+$/.test(entry.team) ? `Team ${entry.team}` : entry.team;
        return `<option value="${escapeHtml(entry.slug)}" ${selected ? "selected" : ""}>${escapeHtml(optionLabel)}</option>`;
      }).join("");
      return `<optgroup label="${label}">${options}</optgroup>`;
    }).join("")}</select>`;
  };

  const validationTable = (group: ValidationGroup): string => {
    const features = group.features ?? {};
    return `<table class="validation-table"><thead><tr><th>Measurement</th><th>Held-out edge vs league (95% interval)</th><th>Model</th><th>League</th><th>n</th><th>Status</th></tr></thead><tbody>${Object.entries(validationLabels).map(([key, label]) => {
      const metric = key === "habits_strong" ? group.habits_strong : features[key] ?? group[key as keyof ValidationGroup];
      if (!metric || Array.isArray(metric) || typeof metric !== "object" || !("difference_interval" in metric)) return "";
      const interval = metric.difference_interval ?? [null, null];
      const formatValue = (value: number | null): string => key === "e" && value !== null ? value.toFixed(2) : formatPercent(value, 1);
      const passed = key === "habits_strong" ? group.habits_strong?.passed === true : (group.passed ?? []).includes(key);
      const difference = metric.model_rate !== null && metric.baseline_rate !== null
        ? key === "e" ? metric.baseline_rate - metric.model_rate : metric.model_rate - metric.baseline_rate
        : null;
      const edgeInterval = key === "e"
        ? [interval[1] === null ? null : -interval[1], interval[0] === null ? null : -interval[0]]
        : interval;
      const edge = key === "e"
        ? `${difference === null ? "—" : `${difference >= 0 ? "+" : ""}${difference.toFixed(2)} s`} [${edgeInterval[0] === null ? "—" : `${edgeInterval[0] >= 0 ? "+" : ""}${edgeInterval[0].toFixed(2)} s`}, ${edgeInterval[1] === null ? "—" : `${edgeInterval[1] >= 0 ? "+" : ""}${edgeInterval[1].toFixed(2)} s`}]`
        : `${formatPp(difference === null ? null : difference * 100)} [${formatPp(interval[0] === null ? null : interval[0] * 100)}, ${formatPp(interval[1] === null ? null : interval[1] * 100)}]`;
      return `<tr><td>${label}</td><td>${edge}</td><td>${formatValue(metric.model_rate)}</td><td>${formatValue(metric.baseline_rate)}</td><td>${formatCount(metric.n)}</td><td>${passed ? "Passed" : "Not passed"}</td></tr>`;
    }).join("")}</tbody></table>`;
  };

  const aboutDialog = (): string => `<dialog id="about-dialog" aria-labelledby="about-title">
    <div class="dialog-head"><h2 id="about-title">About the numbers</h2><button class="quiet-button" data-action="close-about" aria-label="Close dialog">Close</button></div>
    <p class="dialog-intro">Held-out validation compares each model with the league baseline. Rates are shown as percentages; retake delay is measured as mean absolute error. Intervals use a series-level cluster bootstrap.</p>
    ${index ? `<section><h3>Team-specific check</h3><p>${escapeHtml(formatTeamSpecificConclusion(index.validation))}</p>${formatTeamSpecificTable(index.validation)}</section>` : ""}
    ${index ? `<p>We measured ${Math.max(index.validation.vct.measured ?? 0, index.validation.gc.measured ?? 0)} candidate signals on held-out matches; these passed: ${(["vct", "gc"] as const).map((groupName) => `${groupName === "vct" ? "VCT" : "Game Changers"}: ${(index!.validation[groupName].passed ?? []).map((key) => escapeHtml(validationLabels[key] ?? key)).join(", ") || "none"}`).join("; ")}.</p>` : ""}
    ${index ? (["vct", "gc"] as const).map((groupName) => {
      const group = index!.validation[groupName];
      const groupLabel = groupName === "vct" ? "VCT" : "Game Changers";
      const coverage = formatGroupCoverage(groupLabel, index!.event_coverage?.[groupName]);
      const utilityCheck = group.features?.c?.team_specific_check;
      const placeboSentence = formatUtilityPlaceboSentence(utilityCheck?.placebo_rate, utilityCheck?.league_rate);
      return `<section><h3>${groupLabel}</h3><p class="event-coverage">${escapeHtml(coverage)}</p>${placeboSentence ? `<p class="placebo-explanation">${escapeHtml(placeboSentence)}</p>` : ""}${validationTable(group)}<p class="not-built">Not built: ${escapeHtml((group.not_built ?? []).join(", ") || "none listed")}.</p></section>`;
    }).join("") : ""}
    ${index?.method?.length ? `<section><h3>Method</h3><ul>${index.method.map((line) => `<li>${escapeHtml(line)}</li>`).join("")}</ul></section>` : ""}
    <p>Match data is the official GRID esports data provided for this hackathon and is shown only as aggregates. Raw data is not included in this repository or the app; it can be loaded from the GRID starter repository through STL_DATA_DIR.</p>
    <p>Callout names and the minimap coordinate transform come from the community API valorant-api.com, which is not affiliated with Riot Games.</p>
    <p>The MIT License in LICENSE covers this code only, not GRID data.</p>
    <p>This project isn't endorsed by Riot Games and doesn't reflect the views or opinions of Riot Games or anyone officially involved in producing or managing Riot Games properties. Riot Games, and all associated properties are trademarks or registered trademarks of Riot Games, Inc.</p>
  </dialog>`;

  const operatorSection = (operator?: OperatorSummary): string => {
    if (!operator) return "";
    const displayed = operator.fallback === "all_maps" && operator.all_maps ? operator.all_maps : operator;
    const defence = displayed.defence_rounds;
    const holders = displayed.holders.map((holder) => `<li>${escapeHtml(holder.player)} · ${escapeHtml(featureLabel(holder.agent))} · ${formatKn(holder.rounds, defence.operator_k)} Operator rounds</li>`).join("");
    const positionWindows = [["0–20 s", "t10", "0_20"], ["20–40 s", "t30", "20_40"]] as const;
    const spots = positionWindows.map(([label, window, forwardWindow]) => {
      const positionWindow = displayed.position_windows[window];
      const windowN = positionWindow?.n ?? displayed.forward[forwardWindow]?.n ?? 0;
      const entries = Object.entries(positionWindow?.spots ?? {}).map(([name, k]) => ({ name, k }));
      return `<section><h4>${label}</h4><ul>${entries.map((spot) => `<li>${escapeHtml(spot.name)} ${formatKn(spot.k, windowN)}</li>`).join("") || "<li>No samples</li>"}</ul></section>`;
    }).join("");
    const forward = (["0_20", "20_40"] as const).map((window) => {
      const value = displayed.forward[window];
      const positionKey = window === "0_20" ? "t10" : "t30";
      const windowN = displayed.position_windows[positionKey]?.n ?? value?.n ?? 0;
      return value ? `<li>${window === "0_20" ? "0–20" : "20–40"} s forward ${formatKn(value.k, windowN)}</li>` : "";
    }).join("");
    const mainHolder = displayed.main_holder
      ? `<p>Main holder ${escapeHtml(displayed.main_holder.name)} (${escapeHtml(featureLabel(displayed.main_holder.agent))}) ${formatKn(displayed.main_holder.k, displayed.main_holder.n)} rounds · someone else ${formatKn(displayed.others_k, displayed.main_holder.n)}</p>`
      : "<p>No Operator holders observed.</p>";
    const fallbackNote = operator.fallback === "all_maps" ? " <span class=\"today-scope\">All maps</span>" : "";
    const layerActions = operator.fallback === "all_maps" ? "" : `<div class="operator-layer-actions">
        <button class="text-button" data-action="operator-layer" data-window="0-20" aria-pressed="${operatorLayerActive && state?.t === "0-20"}">Show 0–20 s holder layer</button>
        <button class="text-button" data-action="operator-layer" data-window="20-40" aria-pressed="${operatorLayerActive && state?.t === "20-40"}">Show 20–40 s holder layer</button>
      </div>`;
    return `<section class="operator-summary" aria-label="Operator setup summary">
      <h3>Operator setups${fallbackNote}</h3>
      <p>Operator in ${formatKn(defence.operator_k, defence.operator_n)} defence rounds.</p>
      ${mainHolder}
      <h4>Holders</h4><ul>${holders || "<li>No Operator holders observed.</li>"}</ul>
      <div class="operator-window-grid">${spots}</div>
      <h4>Forward</h4><ul>${forward || "<li>No forward samples</li>"}</ul>
      ${layerActions}
      <p class="method-note">${escapeHtml(operator.note)}</p>
    </section>`;
  };

  const todayCard = (item: RecommendationItem): string => {
    const itemKey = keyForItem(item);
    const selected = item.layer && (state?.item === itemKey || (!state?.item && activeMapHighlight?.layer === item.layer)) ? " selected" : "";
    const coverage = formatMatchCoverage(item.matches_seen, item.matches_total);
    const side = item.side ? `<span class="side-tag">${item.side === "their_attack" ? "Their attack" : "Their defence"}</span>` : "";
    const shownItem = teamData?.self_scout
      ? { ...item, headline: item.self_headline ?? item.headline, detail: "", plan: item.self_plan ?? item.plan }
      : item;
    const scopeLabel = item.descriptive ? "Descriptive" : item.scope === "all_maps" ? "All maps" : item.scope === "other_map" ? item.map : "";
    const scopeHint = item.scope === "other_map" ? "Other map" : "";
    const notes = [...new Set([item.note, item.team_specific === false ? "Also common in the league" : undefined].filter((note): note is string => Boolean(note)))];
    const plan = item.descriptive ? "" : shownItem.plan;
    return `<article class="today-card${selected}${item.descriptive ? " descriptive" : ""}" data-feature="${escapeHtml(item.feature)}" data-layer-name="${escapeHtml(item.layer?.name ?? "")}" data-action="select-item" data-item="${escapeHtml(itemKey)}">
      <button class="line-button today-line" data-action="select-item" data-item="${escapeHtml(itemKey)}">${escapeHtml(formatRecommendationHeadline(shownItem))}</button>
      <div class="today-metric">${item.stat || Number.isFinite(item.k) ? `<strong>${escapeHtml(formatRecommendationStat(item))}</strong>` : ""}${coverage ? `<span class="match-coverage">${escapeHtml(coverage)}</span>` : ""}${side}</div>
      ${scopeLabel ? `<span class="today-scope">${escapeHtml(scopeLabel)}</span>` : ""}${scopeHint ? `<span class="scope-hint">${scopeHint}</span>` : ""}${notes.map((note) => `<span class="team-specific-note">${escapeHtml(note)}</span>`).join("")}
      ${shownItem.detail ? `<p class="recommendation-detail">${escapeHtml(shownItem.detail)}</p>` : ""}
      ${plan ? `<p class="recommendation-plan"><span class="suggestion-label">Suggestion</span><strong>Plan for it</strong> ${escapeHtml(plan)}</p>` : ""}
      <button class="outline-button" data-action="watch" data-item="${escapeHtml(itemKey)}">Rounds to watch</button>
    </article>`;
  };

  const recommendationList = (items: RecommendationItem[], summary = "", note = "", time = ""): string => {
    const { passing, descriptive, unvalidated, insufficient } = partitionRecommendations(items);
    const first = passing[0];
    const firstDisplay = first && teamData?.self_scout
      ? { ...first, headline: first.self_headline ?? first.headline, detail: first.self_plan ?? first.detail, plan: "" }
      : first;
    const primary = first
      ? `<p class="conclusion conclusion-primary"><strong>${escapeHtml(formatRecommendationHeadline(firstDisplay))}</strong><span>${escapeHtml(formatRecommendationStat(first))}${time ? ` · at ${time}` : ""}</span></p>`
      : summary ? `<p class="conclusion">${escapeHtml(formatTimedSummary(summary, time))}</p>` : "";
    const remaining = passing.slice(1).map((item) => formatRecommendationRow(
      teamData?.self_scout
        ? { ...item, headline: item.self_headline ?? item.headline, detail: item.self_plan ?? item.detail, plan: "" }
        : item,
      keyForItem(item),
      state?.item === keyForItem(item),
      false,
      watchPanel(item, "list"),
    )).join("");
    const unvalidatedGroup = state?.tab !== "attack_plan" && unvalidated.length
      ? `<section class="unvalidated-group"><h3>Not validated for this league</h3>${unvalidated.map((item) => formatRecommendationRow(
        teamData?.self_scout
          ? { ...item, headline: item.self_headline ?? item.headline, detail: item.self_plan ?? item.detail, plan: "" }
          : item,
        keyForItem(item),
        state?.item === keyForItem(item),
        true,
        watchPanel(item, "list"),
      )).join("")}</section>`
      : "";
    const descriptiveGroup = descriptive.length
      ? `<section class="descriptive-group"><h3>Descriptive observations</h3>${descriptive.map((item) => formatRecommendationRow(
        teamData?.self_scout
          ? { ...item, headline: item.self_headline ?? item.headline, detail: item.self_plan ?? item.detail, plan: "" }
          : item,
        keyForItem(item),
        state?.item === keyForItem(item),
        false,
        watchPanel(item, "list"),
      )).join("")}</section>`
      : "";
    const insufficientGroup = insufficient.length
      ? `<section class="unvalidated-group"><h3>Insufficient league baseline</h3>${insufficient.map((item) => formatRecommendationRow(
        teamData?.self_scout
          ? { ...item, headline: item.self_headline ?? item.headline, detail: item.self_plan ?? item.detail, plan: "" }
          : item,
        keyForItem(item),
        state?.item === keyForItem(item),
        false,
        watchPanel(item, "list"),
      )).join("")}</section>`
      : "";
    return `${primary}${remaining ? `<div class="recommendation-list">${remaining}</div>` : ""}${descriptiveGroup}${unvalidatedGroup}${insufficientGroup}${note ? `<p class="descriptive-note"><span>0:20 (not validated)</span>${escapeHtml(note)}</p>` : ""}`;
  };

  const habitSection = (data: TeamMapData): string => {
    const viewSwitch = `<div class="habit-switch" aria-label="Opponent habits view"><button class="${habitView === "players" ? "active" : ""}" data-action="habit-view" data-view="players" aria-pressed="${habitView === "players"}">Players</button><button class="${habitView === "operator" ? "active" : ""}" data-action="habit-view" data-view="operator" aria-pressed="${habitView === "operator"}">Operator</button></div>`;
    if (habitView === "operator") return `${viewSwitch}${operatorSection(data.operator)}`;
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
      const baseline = habit.baseline === "insufficient"
        ? `<span class="baseline-status">Baseline insufficient</span>`
        : `<span>vs league ${formatPp(habit.vs_league_pp)}</span>`;
      return `<article class="habit-row${selected}">
        <button class="line-button habit-select" data-action="select-item" data-item="${escapeHtml(key)}"><strong>${escapeHtml(habit.player)}</strong> <span>(${escapeHtml(agent)}) · ${escapeHtml(habit.zone)}</span></button>
        <span>${formatKn(habit.k, habit.n)}</span><span class="status-chip ${status}">${escapeHtml(habit.label)}</span>
        ${baseline}<span>${formatHeldMatch(habit.held_k, habit.held_n)}</span>
      </article>`;
    }).join("");
    const cards: (Habit | null)[] = habits.slice(0, 5);
    while (cards.length < 5) cards.push(null);
    return `${viewSwitch}<p class="conclusion">${escapeHtml(conclusion)}</p>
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
    const highlight = activeMapHighlight ?? undefined;
    drawMap(canvas, mapData, highlight);
    resizeObserver = new ResizeObserver(() => drawMap(canvas, mapData!, highlight));
    resizeObserver.observe(canvas);
  };

  const render = (): void => {
    if (!mount || !index || !teamData || !mapData || !state) return;
    const team = visibleTeam();
    const maps = team?.maps ?? [];
    const lists: Record<TabId, RecommendationItem[]> = {
      attack_plan: teamData.attack_plan,
      utility: teamData.utility,
      weak_spots: teamData.weak_spots,
      habits: [],
    };
    const today = teamData.today;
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

    if (selectedRecommendation) {
      activeMapHighlight = selectedRecommendation.layer ? {
        feature: selectedRecommendation.feature,
        text: `${formatRecommendationHeadline(selectedRecommendation)} ${selectedRecommendation.line}`,
        site: selectedRecommendation.site,
        layer: selectedRecommendation.layer,
      } : null;
      operatorLayerActive = false;
    } else if (selectedHabit) {
      const selectedHabitTitle = `${selectedHabit.player} holds ${selectedHabit.zone} at 0:15`;
      const habitLayer = teamData.habit_items?.find(
        (item) => item.title === selectedHabitTitle,
      )?.layer;
      activeMapHighlight = habitLayer ? {
        feature: "habit",
        zone: selectedHabit.zone,
        text: `${selectedHabit.player} ${selectedHabit.zone}`,
        layer: habitLayer,
      } : null;
    } else if (operatorLayerActive && teamData.operator?.layers) {
      const layerKey = state.t === "0-20" ? "0_20" : "20_40";
      activeMapHighlight = { feature: "operator", text: "Operator holder positions", layer: teamData.operator.layers[layerKey] };
    } else {
      const mapItem = today.find((item) => item.layer);
      activeMapHighlight = mapItem?.layer ? {
        feature: mapItem.feature,
        text: `${formatRecommendationHeadline(mapItem)} ${mapItem.line}`,
        site: mapItem.site,
        layer: mapItem.layer,
      } : null;
    }

    const densityCells = activeMapHighlight?.layer?.cells ?? mapData.cells;
    const densityValues = densityThresholds(densityCells);
    const densityLabels = densityLegendLabels(densityValues);
    const legendTitle = activeMapHighlight?.layer?.name
      ?? activeMapHighlight?.layer?.spot?.name
      ?? (operatorLayerActive ? "Operator holder positions" : activeMapHighlight?.text ?? "All player positions");
    const legendUnit = activeMapHighlight?.feature === "c" ? "casts" : "rounds";
    const mapLegend = `<div class="map-legend" aria-label="${legendUnit === "casts" ? "Casts" : "Rounds"} density legend"><span class="legend-title">${escapeHtml(legendTitle)}</span><span class="legend-label">${legendUnit}</span><div class="legend-steps">${densityLabels.map((label, step) => `<span class="legend-step"><i style="background:${densityColors[step]}"></i>${label}</span>`).join("")}</div></div>`;

    if (search.get("view") === "brief") {
      const briefItems = selectBriefItems(teamData);
      const topItem = briefItems[0];
      const isSelfScout = teamData.self_scout;
      const briefMapTitle = topItem?.layer?.name ?? "All player positions";
      const cards = briefItems.map((item) => {
        const headline = isSelfScout ? item.self_headline ?? item.headline : item.headline;
        const plan = isSelfScout ? item.self_plan ?? item.plan : item.plan;
        return `<article class="brief-card${item.descriptive ? " descriptive" : ""}">
          <h3>${escapeHtml(headline ?? item.title)}</h3>
          <p class="brief-stat">${escapeHtml(formatRecommendationStat(item))} · ${escapeHtml(formatMatchCoverage(item.matches_seen, item.matches_total) ?? "Match coverage unavailable")}</p>
          <p>${escapeHtml(item.descriptive ? "Descriptive observation; no plan." : plan || "No plan available.")}</p>
        </article>`;
      }).join("");
      mount.innerHTML = `<main class="brief-page">
        <header class="brief-header"><div><p class="eyebrow">Scouting brief</p><h1>${escapeHtml(teamData.team)} · ${escapeHtml(teamData.map.replace(/[_-]+/g, " ").replace(/\b\w/g, (letter) => letter.toUpperCase()))}</h1><p class="selection-period">Data period: ${escapeHtml(formatDataPeriod(teamData.data_period))}</p></div><button class="brief-print" data-action="print-brief">Print</button></header>
        <div class="brief-layout"><section class="brief-items"><h2>Strongest signals</h2>${cards || "<p>No aggregate signals are available for this selection.</p>"}</section>
          <section class="brief-map"><h2>Top item map layer</h2><canvas id="brief-map" aria-label="Map layer for the strongest item" role="img"></canvas><p class="legend-title">${escapeHtml(briefMapTitle)}</p></section>
        </div>
        <footer class="brief-notice">Official GRID esports data for this hackathon, shown only as aggregates. Raw data is not included. This project is not endorsed by Riot Games.</footer>
      </main>`;
      const briefCanvas = mount.querySelector<HTMLCanvasElement>("#brief-map");
      if (briefCanvas) {
        drawMap(briefCanvas, mapData, topItem?.layer ? {
          feature: topItem.feature,
          text: formatRecommendationHeadline(topItem),
          site: topItem.site,
          layer: topItem.layer,
        } : undefined);
      }
      return;
    }

    const tabTime = state.tab === "utility" ? "0:20" : state.tab === "habits" ? "0:15" : "0:40";
    const todayTitle = teamData.self_scout ? "What opponents can read about you" : "Use today";
    const todayContent = today.length
      ? today.map((item) => todayCard(item)).join("")
      : `<article class="today-card today-empty-card"><strong>No supported pattern for this team-map yet.</strong><p>Use the tabs to review descriptive observations and map tendencies.</p></article>`;

    mount.innerHTML = `<header class="topbar">
      <div class="brand"><span class="brand-mark">C9</span><strong>Opponent scouting</strong></div>
      <div class="controls">
        <label><span>Team</span>${teamSelect()}</label>
        <label><span>Map</span><select name="map" aria-label="Map">${maps.map((entry) => `<option value="${escapeHtml(entry.map)}" ${entry.map === state?.map ? "selected" : ""}>${escapeHtml(entry.map.replace(/[_-]+/g, " ").replace(/\b\w/g, (letter) => letter.toUpperCase()))}</option>`).join("")}</select></label>
      </div>
      <div class="topbar-actions"><button class="brief-link" data-action="brief">Brief (PDF)</button><button class="about-link" data-action="about">About the numbers</button></div>
    </header>
    ${state.notice ? `<p class="notice" role="status">${escapeHtml(state.notice)}</p>` : ""}
    <main>
      <section class="today-section" aria-labelledby="today-title">
        <div class="section-heading"><div><p class="eyebrow">${escapeHtml(teamData.team)}${teamData.self_scout ? ` <span class="self-scout-tag">Self-scout</span>` : ""} · ${escapeHtml(teamData.map.replace(/[_-]+/g, " ").replace(/\b\w/g, (letter) => letter.toUpperCase()))}</p><h1 id="today-title">${todayTitle}</h1><p class="selection-period">Data period: ${escapeHtml(formatDataPeriod(teamData.data_period))}</p></div></div>
        <div class="today-grid">${todayContent}</div>
        ${todayPanelItem ? watchPanel(todayPanelItem, "today") : ""}
      </section>
      <section class="workspace" aria-label="Opponent analysis">
        <div class="map-panel panel">
          <div class="panel-heading"><h2>${escapeHtml(teamData.map.replace(/[_-]+/g, " ").replace(/\b\w/g, (letter) => letter.toUpperCase()))}</h2><span>Defence tendencies</span></div>
          <canvas id="map-canvas" aria-label="Map density with sites and zones" role="img"></canvas>
          ${mapLegend}
        </div>
        <section class="detail-panel panel" aria-label="Recommendation details">
          <nav class="tabs" aria-label="Analysis tabs">${tabs.map(([id, label]) => `<button class="tab-button${id === state?.tab ? " active" : ""}" data-action="tab" data-tab="${id}" aria-current="${id === state?.tab ? "page" : "false"}"><span>${label}</span></button>`).join("")}</nav>
          <div class="tab-content"><h2 class="visually-hidden">${activeTab}</h2>${isHabits ? habitSection(teamData) : recommendationList(
            mainList,
            state.tab === "attack_plan" ? teamData.attack_plan_summary ?? "" : state.tab === "utility" ? teamData.utility_summary ?? "" : teamData.weak_spots_summary ?? "",
            state.tab === "attack_plan" ? teamData.attack_plan_t20_note ?? "" : "",
            tabTime,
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
      if (!state.item) {
        const firstItem = nextTeam.today.find((item) => item.layer);
        if (firstItem) {
          state.item = keyForItem(firstItem);
          updateUrl(false);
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
      activeMapHighlight = null;
      operatorLayerActive = false;
      habitView = "players";
      watchPanelOpen = false;
      watchPanelLocation = "";
      updateUrl();
      void loadView();
    } else if (target.name === "map") {
      state.map = target.value;
      state.item = "";
      activeMapHighlight = null;
      operatorLayerActive = false;
      habitView = "players";
      watchPanelOpen = false;
      watchPanelLocation = "";
      updateUrl();
      void loadView();
    }
  });

  mount.addEventListener("click", (event) => {
    if (!state) return;
    const target = event.target;
    if (!(target instanceof Element)) return;
    const button = target.closest<HTMLElement>("[data-action]");
    if (!button) return;
    const action = button.dataset.action;
    if (action === "brief") {
      const params = new URLSearchParams({ view: "brief", team: state.team, map: state.map });
      if (dataRoot === "data-fake") params.set("data", "fake");
      window.open(`${window.location.pathname}?${params.toString()}`, "_blank");
    } else if (action === "print-brief") {
      window.print();
    } else if (action === "about") {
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
      operatorLayerActive = false;
      watchPanelOpen = false;
      watchPanelLocation = "";
      updateUrl();
      render();
    } else if (action === "watch") {
      state.item = button.dataset.item ?? "";
      state.notice = "";
      operatorLayerActive = false;
      watchPanelOpen = true;
      watchPanelLocation = button.closest(".today-card") ? "today" : "list";
      updateUrl();
      render();
    } else if (action === "close-watch") {
      watchPanelOpen = false;
      watchPanelLocation = "";
      render();
    } else if (action === "operator-layer") {
      const time = button.dataset.window;
      if (time !== "0-20" && time !== "20-40") return;
      state.t = time;
      operatorLayerActive = true;
      state.item = "";
      state.notice = "";
      watchPanelOpen = false;
      watchPanelLocation = "";
      updateUrl();
      render();
    } else if (action === "habit-view") {
      const view = button.dataset.view;
      if (view === "players" || view === "operator") {
        habitView = view;
        render();
      }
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