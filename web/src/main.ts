import {
  loadIndex,
  loadMap,
  loadRoster,
  loadTeamMap,
  type DataRoot,
  type Habit,
  type IndexData,
  type MapData,
  type OperatorSummary,
  type PlayerCard,
  type PlayerRoster,
  type RecommendationItem,
  type RosterHabit,
  type RosterPlayer,
  type TeamEntry,
  type TeamMapData,
  type TeamProfile,
} from "./data";
import {
  formatGroupCoverage,
  formatHeadlineResult,
  formatFirstScreenTest,
  formatTodayTestLink,
  formatPublicCardTest,
  formatPublicCardScope,
  formatScopePeriod,
  formatScope,
  formatTeamSpecificHeadline,
  displayPlan,
  splitPlan,
  formatAlsoItem,
  formatBriefEvidence,
  formatBriefMarkerRange,
  groupTodayItems,
  selectBriefItems,
  sortOperatorSpots,
} from "./brief";
import {
  escapeHtml,
  featureLabel,
  formatCardHeadline,
  formatCount,
  formatMatchCoverage,
  formatHeldMatch,
  formatKn,
  formatPercent,
  formatPp,
  formatRecommendationCount,
  formatRecommendationStat,
  formatRoute,
  formatRepresentativeWatchRound,
  formatWatchRound,
  groupWatchRounds,
  recommendationDetail,
} from "./format";
import { densityColors, densityLegendLabels, densityThresholds, observeMap, mapRenderMode, routeCallout, type MapHighlight } from "./map";
import { markFocus, returnFocus, type FocusMark } from "./focus";
import { openingMap, parseUrlState, serializeUrlState, type AppState, type TabId, type ViewId } from "./state";
import {
  cardFacets,
  cardKey,
  createCoachStore,
  exportCoachProfile,
  latestRating,
  parseCoachProfile,
  positionReason,
  rateCard,
  rankCards,
  selectExportedUseToday,
  setNote,
  setPrepFirst,
  togglePin,
  toggleHidden,
  type CoachVerdict,
  type PrepFirst,
} from "./coach";
import { COACH_PRESETS } from "./coachPresets";
import { formatHabitLine, habitDataThrough, nextGoalDate, playerBrief, playerLines, playerMap, playerRisk, playerStatus, visibleHabits } from "./players";
import { recomputeUntil, sortEventsByDate, splitAtGoal } from "./habits";
import { abilityColors, abilityIcon, abilityMention, agentBadge, appLogo, pictureIcon, readIconKind } from "./icons";
import { defaultSituation, serializeSituation, situationOptions, siteRanking, sumCells, type SituationFilter } from "./situations";
import "./style.css";

const mount = document.querySelector<HTMLDivElement>("#app");

if (mount) {
  const search = new URLSearchParams(window.location.search);
  const dataRoot: DataRoot = search.get("data") === "fake" ? "data-fake" : "data";
  let index: IndexData | null = null;
  let teamData: TeamMapData | null = null;
  let mapData: MapData | null = null;
  let rosterData: PlayerRoster | null = null;
  let opponentMaps: Record<string, TeamMapData> = {};
  let state: AppState | null = null;
  let selectedRecommendation: RecommendationItem | null = null;
  let selectedHabit: Habit | null = null;
  let activeMapHighlight: MapHighlight | null = null;
  let watchPanelOpen = false;
  let watchPanelLocation: "today" | "list" | "" = "";
  let showAllWatch = false;
  let hiddenOpen = false;
  let teamProfile: TeamProfile | null = null;
  let operatorLayerActive = false;
  let habitView: "players" | "operator" = "players";
  let allOpponentHabitMaps = false;
  let otherOpponentHabits: Habit[] = [];
  let loadingOpponentHabits = false;
  const openPlayerHabits = new Set<string>();
  const allMapPlayerHabits = new Set<string>();
  const habitDates = new Map<string, string>();
  const goalDates = new Map<string, string>();
  const coachStore = createCoachStore();
  let coachProfile = coachStore.get();
  let coachPanelOpen = false;
  let noteEditorKey = "";
  let closingNoteKey = "";
  let mouseHeld = false;
  let focusMark: FocusMark | null = null;
  const openCoachActions = new Set<string>();
  // The page the app opened itself because the asked one was empty. The next team or map starts from Use today again.
  let pickedView: ViewId | null = null;
  const leavePickedView = (): void => {
    if (state && state.view === pickedView) state.view = "today";
    pickedView = null;
  };
  let exampleProfileActive = false;
  let lastTodayContext = "";
  let lastTodayOrder = "";
  let lastTodayProfile = coachProfile;
  let beforeProfile: typeof coachProfile | null = null;
  let lastTodayItems: RecommendationItem[] = [];
  let beforeProfileItems: RecommendationItem[] = [];
  let movedOutItems: RecommendationItem[] = [];
  let requestNumber = 0;
  let resizeObserver: ResizeObserver | null = null;

  const allTeams = (): TeamEntry[] => index ? [...index.groups.vct, ...index.groups.gc] : [];
  const keyForItem = (item: RecommendationItem): string =>
    `${item.feature}|${item.scope === "other_map" ? `${item.map ?? ""}|` : ""}${item.title}`;
  const keyForHabit = (habit: Habit): string => `habit|${habit.player}|${habit.zone}`;

  const updateUrl = (push = true): void => {
    if (!state) return;
    const previous = new URLSearchParams(window.location.search);
    if (state.team !== previous.get("team") || state.map !== previous.get("map") || state.item !== previous.get("item") || state.view !== "today" || (teamData && !watchPanelOpen) || (watchPanelOpen && watchPanelLocation !== "today")) previous.delete("watch");
    if (watchPanelOpen && watchPanelLocation === "today" && state.view === "today") previous.set("watch", "1");
    const url = `${window.location.pathname}${serializeUrlState(state, previous.toString())}${window.location.hash}`;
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

  const aboutDialog = (): string => {
    if (!index) return "";
    const groups = (["vct", "gc"] as const).map((name) => {
      const label = name === "vct" ? "VCT" : "Game Changers";
      const dates = formatGroupCoverage(label, index!.coverage[name]);
      return dates ? `<p class="event-coverage">${escapeHtml(dates)}</p>` : "";
    }).join("");
    const teamSpecificText = formatTeamSpecificHeadline(index.team_specific_headline);
    const teamSpecific = teamSpecificText ? `<p>${escapeHtml(teamSpecificText)}</p>` : "";
    const publicCardText = formatPublicCardTest(index.public_card_test);
    const publicCards = publicCardText ? `<p>${escapeHtml(publicCardText)}</p>` : "";
    const firstScreenText = formatFirstScreenTest(index.public_card_test);
    const firstScreen = firstScreenText ? `<p>${escapeHtml(firstScreenText)}</p>` : "";
    const scopeText = formatPublicCardScope(index.public_card_test);
    const scope = scopeText ? `<p>${escapeHtml(scopeText)}</p>` : "";
    const headlineResult = escapeHtml(formatHeadlineResult(index.headline)).replace(/([+-]\d+(?:\.\d+)? pp)( in (?:VCT|Game Changers) \(95% CI [^)]*\)[,.;:]?)/g, '<span class="headline-result"><span class="headline-number">$1</span><span class="headline-context">$2</span></span>');
    return `<dialog id="about-dialog" aria-labelledby="about-title">
      <div class="dialog-head"><h2 id="about-title">About the numbers</h2><button class="quiet-button" data-action="close-about" aria-label="Close dialog">Close</button></div>
      <section><h3>Data</h3>${groups}</section>
      <section><h3>Headline result · Utility-read match test</h3>${headlineResult ? `<p>${headlineResult}</p>` : ""}${teamSpecific}<p>${escapeHtml(index.method)}</p><h3>Public-card test</h3><p>Utility cards selected from earlier matches are tested on eligible casts in the latest match against a pre-match league baseline. Differences use a series-cluster bootstrap 95% interval; cards are counted when they have an eligible test cast.</p>${publicCards}${firstScreen}${scope}<h3>How to read a card</h3><p>Time zero is the end of the buy phase, when barriers drop; times are elapsed from then. Each denominator counts the eligible rounds described on that card. For utility, it counts the player's defence rounds on that map in which they used the ability before or within 20 s after barriers drop. The league rate compares the same agent and ability on that map, excluding the opponent team.</p></section>
      <p>Cast from means where the player stood when casting. Each counter covers the area around that cast spot. An attacker move is one attacker changing callout between the 20, 30 and 40 s samples after barriers drop; a route is shown with at least 10 moves and a 40% share, from this opponent's defence rounds first, league-wide otherwise.</p>
      <p>Your coach profile stays in your browser.</p>
      <p class="legal-notice">Match data is the official GRID esports data provided for this hackathon and is shown only as aggregates. The repository and the app contain aggregates of this data only. Match data loads from the GRID starter repository through STL_DATA_DIR.</p>
      <p class="legal-notice">Callout names and the minimap coordinate transform come from the community API valorant-api.com, which is not affiliated with Riot Games.</p>
      <p class="legal-notice">This project isn't endorsed by Riot Games and doesn't reflect the views or opinions of Riot Games or anyone officially involved in producing or managing Riot Games properties. Riot Games, and all associated properties are trademarks or registered trademarks of Riot Games, Inc.</p>
    </dialog>`;
  };

  const operatorSection = (operator?: OperatorSummary): string => {
    if (!operator) return "";
    const usesAllMaps = operator.fallback === "all_maps";
    const displayed = usesAllMaps && operator.all_maps ? operator.all_maps : operator;
    const defence = displayed.defence_rounds;
    const scope = usesAllMaps ? teamData?.operator_all_maps_scope : teamData?.operator_scope;
    const holders = displayed.holders.map((holder) => `<li>${escapeHtml(holder.player)} · ${agentBadge(holder.agent)}${escapeHtml(featureLabel(holder.agent))} · ${formatKn(holder.rounds, defence.operator_k)} Operator rounds</li>`).join("");
    const positionWindows = [["0–20 s", "t10", "0_20"], ["20–40 s", "t30", "20_40"]] as const;
    const spots = positionWindows.map(([label, window, forwardWindow]) => {
      const positionWindow = displayed.position_windows[window];
      const windowN = positionWindow?.n ?? displayed.forward[forwardWindow]?.n ?? 0;
      const entries = sortOperatorSpots(positionWindow?.spots ?? {});
      return `<section><h4>${label}</h4><ul>${entries.map(([name, k]) => `<li><span>${escapeHtml(name)}</span> <strong>${formatKn(k, windowN)}</strong></li>`).join("")}</ul></section>`;
    }).join("");
    const forward = (["0_20", "20_40"] as const).map((window) => {
      const value = displayed.forward[window];
      const positionKey = window === "0_20" ? "t10" : "t30";
      const windowN = displayed.position_windows[positionKey]?.n ?? value?.n ?? 0;
      return value ? `<li>${window === "0_20" ? "0–20" : "20–40"} s forward ${formatKn(value.k, windowN)}</li>` : "";
    }).join("");
    const mainHolder = displayed.main_holder
      ? `<p>Main holder ${escapeHtml(displayed.main_holder.name)} (${escapeHtml(featureLabel(displayed.main_holder.agent))}) ${formatKn(displayed.main_holder.k, displayed.main_holder.n)} rounds · someone else ${formatKn(displayed.others_k, displayed.main_holder.n)}</p>`
      : "";
    const layerActions = `<div class="operator-layer-actions">
        <button class="text-button" data-action="operator-layer" data-window="0-20" aria-pressed="${operatorLayerActive && state?.t === "0-20"}">Show 0–20 s holder layer</button>
        <button class="text-button" data-action="operator-layer" data-window="20-40" aria-pressed="${operatorLayerActive && state?.t === "20-40"}">Show 20–40 s holder layer</button>
      </div>`;
    return `<section class="operator-summary" aria-label="Operator spots summary">
      <h3>${pictureIcon("scope", 18)}Operator spots${usesAllMaps ? " · All maps" : ""}</h3>
      <p class="scope-meta">Operator in ${defence.operator_k} of ${defence.operator_n} defence rounds${scope?.rounds === defence.operator_n ? ` · ${escapeHtml(formatScope(scope, usesAllMaps ? "all maps" : featureLabel(teamData!.map)))}` : "."}</p>
      ${usesAllMaps && teamData?.operator_scope?.rounds === operator.defence_rounds.operator_n ? `<p class="scope-meta">On ${escapeHtml(featureLabel(teamData.map))}: Operator in ${operator.defence_rounds.operator_k} of ${operator.defence_rounds.operator_n} defence rounds · ${escapeHtml(formatScope(teamData.operator_scope, featureLabel(teamData.map)))}</p>` : ""}
      ${mainHolder}
      <h4>Holders</h4><ul class="operator-holders">${holders}</ul>
      <div class="operator-window-grid">${spots}</div>
      <h4>Forward</h4><ul>${forward}</ul>
      ${layerActions}
      <p class="method-note">Holder: player with an Operator at the end of the buy phase. Position and forward counts use Operator defence rounds where the holder was alive at the sample time; samples are 10 or 15 s and 30 s after barriers drop.</p>
    </section>`;
  };

  const coachKeyFor = (item: RecommendationItem): string =>
    cardKey(state?.team ?? "", state?.map ?? "", item);

  const coachActions = (item: RecommendationItem): string => {
    const key = coachKeyFor(item);
    const activeRating = latestRating(coachProfile, key);
    const pinned = coachProfile.pins.includes(key);
    const open = noteEditorKey === key;
    const expanded = openCoachActions.has(key);
    const mark = [activeRating ? "Rated" : "", pinned ? "Pinned" : ""].filter(Boolean).join(" and ");
    return `<div class="coach-controls"><button class="coach-toggle" data-action="coach-toggle" data-card-key="${escapeHtml(key)}" aria-label="Rate, pin or note" aria-expanded="${expanded}">Rate · Pin${mark ? ` <span class="coach-mark" aria-label="${mark}" title="${pinned ? "Pinned" : mark}">✓</span>` : ""}</button>
    <div class="coach-card-actions" aria-label="Coach controls"${expanded ? "" : " hidden"}>
      <button class="coach-icon-button${activeRating === "useful" ? " active" : ""}" data-action="coach-rate" data-verdict="useful" data-card-key="${escapeHtml(key)}" aria-label="Useful" aria-pressed="${activeRating === "useful"}" title="Useful">✓ <span>Useful</span></button>
      <button class="coach-icon-button${activeRating === "not_useful" ? " active" : ""}" data-action="coach-rate" data-verdict="not_useful" data-card-key="${escapeHtml(key)}" aria-label="Not useful" aria-pressed="${activeRating === "not_useful"}" title="Not useful">× <span>Not useful</span></button>
      <button class="coach-icon-button${activeRating === "known" ? " active" : ""}" data-action="coach-rate" data-verdict="known" data-card-key="${escapeHtml(key)}" aria-label="Already know" aria-pressed="${activeRating === "known"}" title="Already know">◉ <span>Know it</span></button>
      <button class="coach-icon-button${pinned ? " active" : ""}" data-action="coach-pin" data-card-key="${escapeHtml(key)}" aria-label="Pin to brief" aria-pressed="${pinned}" title="Pin to brief">◆ <span>Pin</span></button>
      <button class="coach-icon-button${open ? " active" : ""}" data-action="coach-note" data-card-key="${escapeHtml(key)}" aria-label="Note" aria-pressed="${open}" title="Note">✎ <span>Note</span></button>
      <button class="coach-icon-button" data-action="coach-hide" data-card-key="${escapeHtml(key)}" aria-label="Hide">◌ <span>Hide</span></button>
    </div></div>`;
  };

  const todayCard = (
    item: RecommendationItem,
    location: "today" | "list" = "today",
    positionChanged = false,
    reasonContext?: Parameters<typeof positionReason>[5],
    also: RecommendationItem[] = [],
  ): string => {
    const itemKey = keyForItem(item);
    const key = coachKeyFor(item);
    const selected = item.layer && (state?.item === itemKey || (!state?.item && activeMapHighlight?.layer === item.layer)) ? " selected" : "";
    const otherMap = item.scope === "other_map" && item.map ? featureLabel(item.map) : undefined;
    const coverage = formatMatchCoverage(item.matches_seen, item.scope === "other_map" ? undefined : teamData?.situations?.scope?.matches, otherMap);
    const [comparison] = formatRecommendationStat(item).split(" · ");
    const count = formatRecommendationCount(item);
    const route = formatRoute(item, teamData?.team ?? "");
    const shownItem = teamData?.self_scout
      ? { ...item, headline: item.kind === "utility" ? item.headline : item.self_headline ?? item.headline, detail: item.self_headline ?? item.detail, plan: item.self_plan ?? item.plan }
      : item;
    const headline = `${otherMap ? `${otherMap} · ` : ""}${formatCardHeadline(shownItem)}`;
    const detail = recommendationDetail(shownItem);
    const seen = formatRepresentativeWatchRound(item.watch ?? []);
    const reason = positionReason(item, teamData?.team ?? "", state?.map ?? "", coachProfile, positionChanged, reasonContext);
    const note = coachProfile.notes[key];
    const noteEditor = noteEditorKey === key
      ? `<textarea class="coach-note-input" data-action="coach-note-field" data-card-key="${escapeHtml(key)}" aria-label="Note for ${escapeHtml(formatCardHeadline(shownItem))}" maxlength="280">${escapeHtml(note ?? "")}</textarea>`
      : "";
    const plan = displayPlan(shownItem.plan ?? "");
    const planParts = splitPlan(plan);
    const rate = formatPercent(item.rate);
    const comparisonSuffix = comparison.startsWith(rate) ? comparison.slice(rate.length) : comparison;
    return `<article class="today-card${selected}" data-card-location="${location}" data-feature="${escapeHtml(item.feature)}" data-layer-name="${escapeHtml(item.layer?.name ?? "")}" data-action="select-item" data-item="${escapeHtml(itemKey)}">
      ${selected ? `<span class="on-map-tag">On map</span>` : ""}
      <div class="today-title-row"><span class="ability-well" style="background:${abilityColors[readIconKind(item)]}24">${pictureIcon(readIconKind(item))}</span><button class="line-button today-line" data-action="select-item" data-item="${escapeHtml(itemKey)}">${escapeHtml(headline)}</button>${item.player || item.agent ? `<span class="today-agent">${item.agent ? agentBadge(item.agent) : ""}${escapeHtml([item.player, item.agent ? featureLabel(item.agent) : ""].filter(Boolean).join(", "))}</span>` : ""}</div>
      <div class="today-metric"><strong><span class="big-rate">${escapeHtml(rate)}</span> <span class="comparison-stack"><span class="habit-rate-label">${rateLabel(item)}</span><span class="comparison-suffix">${escapeHtml(comparisonSuffix)}</span></span></strong><span class="metric-count"><span class="visually-hidden" aria-hidden="true"> · </span><span class="metric-group"><span class="metric-value">${escapeHtml(count.value)}</span> <span class="metric-label">${escapeHtml(count.label)}</span></span>${coverage ? `<span class="visually-hidden" aria-hidden="true"> · </span><span class="metric-group"><span class="metric-value">${escapeHtml(coverage.slice(0, coverage.indexOf(" ")))}</span> <span class="metric-label">${escapeHtml(coverage.slice(coverage.indexOf(" ") + 1))}</span></span>` : ""}</span></div>
      <div class="comparison-bars" aria-hidden="true"><span>${escapeHtml(teamData?.team ?? "")}</span><span class="bar-track"><i style="width:${Math.max(0, Math.min(100, (item.rate || 0) * 100))}%"></i></span><span>League</span><span class="bar-track league"><i style="width:${Math.max(0, Math.min(100, (item.league_rate || 0) * 100))}%"></i></span></div>
      ${shownItem.plan ? `<p class="recommendation-plan">${planParts ? `<span class="plan-condition">${escapeHtml(planParts[1])}</span><span class="plan-action">${escapeHtml(planParts[2])}</span>` : escapeHtml(plan)}</p>` : ""}
      ${also.map((entry) => `<p class="today-also">${abilityIcon(entry.ability, 18)}<span class="also-copy">${escapeHtml(formatAlsoItem(entry, teamData?.self_scout)).replace(/^(.*?)( · )(\d+%)/, '<span class="also-title">$1</span>$2<span class="also-rate">$3</span>')}</span></p>`).join("")}
      ${route ? `<p class="utility-route">${escapeHtml(route)}</p>` : ""}
      ${seen ? `<p class="today-seen">${escapeHtml(seen)}</p>` : ""}
      ${location === "today" ? formatBriefEvidence((item.watch ?? []).slice(1)).map((round) => `<p class="today-extra-evidence">${escapeHtml(round)}</p>`).join("") : ""}
      <div class="today-actions">
      ${item.watch?.length ? `<button class="outline-button" data-action="watch" data-item="${escapeHtml(itemKey)}">Rounds to watch</button>` : ""}
      ${detail ? `<details class="recommendation-details"><summary>Details</summary><p class="recommendation-detail">${escapeHtml(detail)}${item.feature === "c" ? " Early = buy phase through 20 s after barriers drop." : ""}</p></details>` : ""}
      ${coachActions(item)}
      </div>
      ${reason ? `<p class="coach-reason">${escapeHtml(reason)}</p>` : ""}
      ${note ? `<p class="coach-note">${escapeHtml(note)}</p>` : ""}${noteEditor}
    </article>`;
  };

  // A weak spot counts rounds won; every other read counts how often a habit showed.
  const rateLabel = (item: RecommendationItem): string => item.kind === "weak_spot" ? "Round win rate" : "Habit rate";

  const recommendationList = (items: RecommendationItem[], today: RecommendationItem[]): string => {
    const visible = items.filter((item) => !coachProfile.hidden?.includes(coachKeyFor(item)));
    const ranked = teamData && state ? rankCards(visible, state.team, state.map, coachProfile) : visible;
    const todayKeys = new Set(today.map(keyForItem));
    const primaryByKey = new Map(groupTodayItems(today).flatMap(({ item, also }) => also.map((entry) => [keyForItem(entry), keyForItem(item)])));
    return `${ranked.map((item, index) => (state?.view === "utility" || state?.view === "attack") && todayKeys.has(keyForItem(item))
      ? `<button class="today-pointer${state.item === (primaryByKey.get(keyForItem(item)) ?? keyForItem(item)) ? " selected" : ""}" data-action="select-item" data-item="${escapeHtml(primaryByKey.get(keyForItem(item)) ?? keyForItem(item))}">${escapeHtml(formatCardHeadline(item))} · In Use today</button>`
      : todayCard(item, "list", items.indexOf(item) !== index)).join("")}${selectedRecommendation ? watchPanel(selectedRecommendation, "list") : ""}`;
  };

  const prepOptions: [PrepFirst, string][] = [
    ["utility", "Utility"],
    ["weak_spots", "Weak spots"],
    ["attack_plan", "Attack plans"],
    ["habits", "Opponent habits"],
    ["operator", "Operator"],
  ];

  const prepButtons = (): string => prepOptions.map(([value, label]) =>
    `<button class="coach-choice${coachProfile.prep_first === value ? " active" : ""}" data-action="coach-prep" data-prep-first="${value}" aria-pressed="${coachProfile.prep_first === value}">${value === "utility" ? abilityIcon("recon-bolt", 16) : value === "weak_spots" ? pictureIcon("weak", 16) : value === "attack_plan" ? pictureIcon("route", 16) : value === "habits" ? abilityIcon("spycam", 16) : pictureIcon("scope", 16)}${label}</button>`,
  ).join("");

  const firstVisitQuestion = (): string => coachStore.questionDone() ? "" : `<section class="coach-question" aria-labelledby="coach-question-title">
    <div><h2 id="coach-question-title">What do you prep first?</h2><p>Choose a starting point for your analysis.</p></div>
    <div class="coach-choices">${prepButtons()}<button class="coach-skip" data-action="coach-skip">Skip</button></div>
  </section>`;

  const coachPanel = (): string => {
    if (!coachPanelOpen) return "";
    const counts = { useful: 0, not_useful: 0, known: 0 };
    for (const event of coachProfile.events) counts[event.verdict] += 1;
    return `<aside class="coach-panel" aria-labelledby="coach-panel-title">
      <div class="coach-panel-head"><h2 id="coach-panel-title">Coach</h2><button class="quiet-button" data-action="coach-close" aria-label="Close coach panel">Close</button></div>
      <section><h3>What do you prep first?</h3><div class="coach-choices">${prepButtons()}</div></section>
      <section><h3>Example profiles</h3>${exampleProfileActive ? `<p class="coach-profile-status">Example profile</p>` : ""}<div class="coach-presets">${COACH_PRESETS.map((preset, presetIndex) => `<button class="outline-button${exampleProfileActive && coachProfile === preset.profile ? " active" : ""}" data-action="coach-preset" data-preset="${presetIndex}" aria-pressed="${exampleProfileActive && coachProfile === preset.profile}">${abilityIcon(presetIndex === 3 ? "trapwire" : presetIndex === 1 ? "spycam" : "recon-bolt", 16)}${escapeHtml(preset.name)}</button>`).join("")}</div></section>
      <section><h3>Ratings</h3><p class="coach-rating-counts">Useful <strong>${counts.useful}</strong> · Not useful <strong>${counts.not_useful}</strong> · Already know <strong>${counts.known}</strong></p></section>
      <section class="coach-panel-actions">
        <button class="outline-button" data-action="coach-export">Export</button>
        <button class="outline-button" data-action="coach-import">Import</button>
        <button class="outline-button" data-action="coach-reset">Reset</button>
        <input class="visually-hidden" type="file" accept="application/json,.json" data-action="coach-import-file" aria-label="Import coach profile">
      </section>
    </aside>`;
  };

  const habitSection = (data: TeamMapData): string => {
    const viewSwitch = "";
    if (habitView === "operator") return `${viewSwitch}${operatorSection(data.operator)}`;
    const habits = (data.habits ?? []).filter((habit) => !habit.map || habit.map.toLowerCase() === data.map.toLowerCase());
    const otherHabits = allOpponentHabitMaps ? [...(data.habits ?? []).filter((habit) => habit.map && habit.map.toLowerCase() !== data.map.toLowerCase()), ...otherOpponentHabits] : [];
    const top = habits[0];
    const conclusion = top
      ? `<p class="conclusion">${escapeHtml(`${top.player} (${top.agent.toLowerCase() === "kay/o" ? "KAY/O" : featureLabel(top.agent)}) most often held ${top.zone} in ${formatKn(top.k, top.n)} defence rounds with a position sample 15 s after barriers drop.`)}</p>`
      : "";
    const habitRows = [...habits, ...otherHabits].map((habit) => {
      const key = keyForHabit(habit);
      const otherMap = habit.map && habit.map.toLowerCase() !== data.map.toLowerCase() ? habit.map : "";
      const selected = !otherMap && state?.item === key ? " selected" : "";
      const status = habit.label === "Strong" ? "strong" : habit.label === "Lean" ? "lean" : "changing";
      const agent = habit.agent.toLowerCase() === "kay/o" ? "KAY/O" : featureLabel(habit.agent);
      const ability = abilityMention(habit.zone);
      return `<article class="habit-row${selected}">
        <button class="line-button habit-select" data-action="${otherMap ? "select-habit-map" : "select-item"}" data-item="${escapeHtml(key)}" ${otherMap ? `data-map="${escapeHtml(otherMap)}"` : ""}>${ability ? abilityIcon(ability, 18) : ""}<strong>${escapeHtml(habit.player)}</strong> <span>(${agentBadge(habit.agent)}${escapeHtml(agent)}) · ${escapeHtml(habit.zone)}${otherMap ? ` · ${escapeHtml(featureLabel(otherMap))}` : ""}</span></button>
        <span class="habit-count">${formatKn(habit.k, habit.n)}</span><span class="status-chip ${status}">${escapeHtml(habit.label)}</span>
        <span>${formatPp(habit.vs_league_pp)}</span><span>${formatHeldMatch(habit.held_k, habit.held_n)}</span>
      </article>`;
    }).join("");
    const cards: PlayerCard[] = data.players.slice(0, 5);
    // A card can repeat a habit listed above it. Both then use the league rate of the habit, so the two lines agree.
    const leagueRate = (card: PlayerCard): number | null => habits.find((habit) => card.window === "t15" && habit.player === card.player
      && habit.agent === card.agent && habit.zone === card.top_zone && habit.k === card.k && habit.n === card.n)?.league_rate ?? card.league_rate;
    const nothing = habitRows || cards.length || loadingOpponentHabits ? "" : allOpponentHabitMaps ? "No habits on any map." : `No habits or player cards on ${featureLabel(data.map)}.`;
    return `${viewSwitch}<button class="outline-button" data-action="toggle-opponent-habit-maps" aria-pressed="${allOpponentHabitMaps}">All maps</button>${loadingOpponentHabits ? "<p>Loading other maps…</p>" : ""}${conclusion}
      ${habitRows ? `<div class="habit-list">${habitRows}</div>` : ""}
      ${nothing ? `<p>${escapeHtml(nothing)}</p>` : ""}${cards.length ? `<h3 class="player-cards-title">Player cards</h3><p>Counts are defence rounds with the player's position sampled at the indicated time after barriers drop.</p>` : ""}
      <div class="player-cards">${cards.map((card) => {
        const changing = card.share < 0.55;
        const agent = card.agent.toLowerCase() === "kay/o" ? "KAY/O" : featureLabel(card.agent);
        return `<article class="player-card">
          <strong>${escapeHtml(card.player)}</strong><span>${agentBadge(card.agent)}${escapeHtml(agent)} · ${escapeHtml(card.top_zone)} · ${escapeHtml(card.window.replace(/^t/, ""))} s after barriers drop</span>
          <span>${formatKn(card.k, card.n)} · ${formatPercent(card.share)} share · league ${formatPercent(leagueRate(card))}</span>
          ${changing ? `<span class="changes-often">Changes often</span>` : ""}
        </article>`;
      }).join("")}</div>`;
  };

  const habitId = (player: RosterPlayer, habit: RosterHabit): string => JSON.stringify([player.player, habit.key]);
  const habitMetric = (counts: { k: number; n: number; rate: number | null }): string =>
    `${formatKn(counts.k, counts.n)} · ${counts.rate === null ? "—" : formatPercent(counts.rate)}`;

  const goalComparison = (habit: RosterHabit, goalDate: string, date: string): string => {
    const split = splitAtGoal(habit.series, goalDate, date);
    return `<span>Before ${escapeHtml(goalDate)}<br><strong>${habitMetric(split.before)}</strong></span><span>From ${escapeHtml(goalDate)}<br><strong>${habitMetric(split.after)}</strong></span>`;
  };

  const playerHabit = (player: RosterPlayer, habit: RosterHabit, habitIndex: number): string => {
    const id = habitId(player, habit);
    const dates = [...new Set(habit.series.map((entry) => entry.date.slice(0, 10)).filter(Boolean))].sort();
    const date = dates.includes(habitDates.get(id) ?? "") ? habitDates.get(id)! : dates[dates.length - 1] ?? "";
    const goal = coachProfile.goals.find((entry) => entry.player === player.player && entry.habit_key === habit.key);
    const events = sortEventsByDate(habit.by_event, habit.series);
    const dataThrough = habitDataThrough(habit, player.last_match);
    const goalDate = goalDates.get(id) ?? (nextGoalDate(player.last_match?.slice(0, 10)) || nextGoalDate(dataThrough));
    const habitLine = formatHabitLine(habit, state?.map ?? "");
    const rate = habit.n ? Math.round(100 * habit.k / habit.n) : 0;
    return `<section class="player-habit" data-habit-index="${habitIndex}">
      <h4 class="visually-hidden">on ${agentBadge(habit.agent)}${escapeHtml(featureLabel(habit.agent))} · ${abilityMention(habit.zone) ? abilityIcon(abilityMention(habit.zone), 18) : ""}${escapeHtml(habitLine)}</h4>
      <div class="habit-headline" aria-hidden="true"><div class="habit-subject">${agentBadge(habit.agent)}<strong>${escapeHtml(featureLabel(habit.agent))} · ${escapeHtml(habitLine.split(" · ")[0])}</strong></div><div class="habit-rate">${rate}%</div><div class="habit-headline-bar"><i style="width:${Math.max(0, Math.min(100, rate))}%"></i></div><p class="habit-headline-meta">${habit.k} of ${habit.n} defence rounds with a position sample · ${escapeHtml(featureLabel(habit.map))}</p></div>
      <div class="habit-events">${events.map((entry) => `<div class="habit-event"><span class="habit-event-name">${escapeHtml(entry.event)}</span><div class="habit-event-row"><span class="habit-bar"><span style="width:${entry.n ? Math.max(0, Math.min(100, 100 * entry.k / entry.n)) : 0}%"></span></span><span>${formatKn(entry.k, entry.n)}</span></div></div>`).join("")}</div>
      ${dates.length ? `<label class="habit-date-label">Through <output class="habit-date">${escapeHtml(date)}</output><input type="range" data-action="habit-date" min="0" max="${dates.length - 1}" value="${dates.indexOf(date)}" aria-label="History date for ${escapeHtml(habit.label)} ${escapeHtml(habit.zone)}"></label><p class="habit-total">${habitMetric(recomputeUntil(habit.series, date))}</p>` : ""}
      ${goal ? `<div class="habit-comparison">${goalComparison(habit, goal.target_date, date)}</div><button class="outline-button" data-action="remove-goal">Remove goal</button>` : `<div class="habit-goal"><label>Goal start <input type="date" data-action="goal-date" value="${escapeHtml(goalDate)}" required></label>${dataThrough ? `<span>Data through ${escapeHtml(dataThrough)}</span>` : ""}<button class="outline-button" data-action="set-goal">Change this habit</button></div>`}
    </section>`;
  };

  const rosterSection = (roster: PlayerRoster, map: string): string => {
    const rosterLines = roster.roster.map((player) => playerLines(player, map, opponentMaps));
    const operatorGroups = new Map<string, { line: Extract<ReturnType<typeof playerLines>[number], { kind: "operator" }>; players: string[] }>();
    rosterLines.forEach((lines, index) => {
      const line = lines.find((entry) => entry.kind === "operator");
      if (!line || line.kind !== "operator" || line.map.toLowerCase() !== map.toLowerCase()) return;
      const key = JSON.stringify(line);
      const group = operatorGroups.get(key) ?? { line, players: [] };
      group.players.push(roster.roster[index].player);
      operatorGroups.set(key, group);
    });
    const shared = [...operatorGroups.values()];
    const cards = roster.roster.map((player, index) => {
      const chosenMap = playerMap(player, map);
      const lines = chosenMap ? playerBrief(player, chosenMap, opponentMaps[chosenMap]) : [];
      return { player, index, chosenMap, lines, priority: lines.some((line) => line.label === "Their risk") ? 0 : lines.some((line) => line.label === "Your lane") ? 1 : 2 };
    }).sort((a, b) => a.priority - b.priority || a.index - b.index);
    return `${shared.length ? `<div class="shared-operator"><span class="visually-hidden">Their Operator · ${shared.map(({ line, players }) => `${escapeHtml(line.site)} side in ${line.k} of ${line.n} Operator defence rounds where the holder was alive at 10 or 15 s after barriers drop · most often ${escapeHtml(line.spot)} · ${escapeHtml(players.join(", "))}`).join("; ")}</span><div aria-hidden="true"><div class="shared-operator-subject"><span class="ability-well">${pictureIcon("scope", 18)}</span><strong>Their Operator</strong></div>${shared.map(({ line, players }) => `<div class="shared-operator-count"><strong>${line.k} of ${line.n}</strong> <span>Operator defence rounds on the ${escapeHtml(line.site)} side</span></div><p>holder alive at 10 or 15 s after barriers drop · most often ${escapeHtml(line.spot)} · ${escapeHtml(players.join(", "))}</p>`).join("")}</div></div>` : ""}<div class="roster-cards">${cards.map(({ player, index, chosenMap, lines }) => {
    const lane = chosenMap ? player.lanes[chosenMap] : null;
    const status = playerStatus(player, chosenMap ?? map, lines);
    const allHabits = visibleHabits(player, map, true);
    const otherHabits = allHabits.some((habit) => habit.map.toLowerCase() !== map.toLowerCase());
    const risk = chosenMap ? playerRisk(player, chosenMap, opponentMaps[chosenMap]) : undefined;
    return `<article class="roster-card" data-player-card="${index}">
      <div class="roster-card-head">${player.agents.map((agent) => agentBadge(agent)).join("")}<div class="roster-identity"><h3>${escapeHtml(player.player)}</h3><p class="roster-meta">${escapeHtml(roster.team)}${player.agents.length ? ` · ${player.agents.map((agent) => escapeHtml(agent.toLowerCase() === "kay/o" ? "KAY/O" : featureLabel(agent))).join(", ")}` : ""} · ${escapeHtml(chosenMap ? `${featureLabel(chosenMap)}${chosenMap !== map ? " · other map" : ""}` : featureLabel(map))}</p></div></div>
      ${lines.map((line) => {
        const original = `${line.label} · ${line.text}${chosenMap !== map ? ` · ${featureLabel(chosenMap!)}` : ""}`;
        if (line.label === "Your lane" && lane) return `<div class="player-brief-line player-lane${lane.share < 0.5 ? " changes-often" : ""}" title="${escapeHtml(original)}"><span class="visually-hidden">${escapeHtml(original)}</span><div class="player-visual" aria-hidden="true"><div class="player-metric"><span class="player-rate">${formatPercent(lane.share)}</span><span class="player-lane-name">lane ${escapeHtml(lane.site)}</span></div><div class="player-bar"><i style="width:${Math.max(0, Math.min(100, lane.share * 100))}%"></i></div><p class="player-metric-meta">${pictureIcon("route", 16)}${Math.round(lane.share * lane.n)} of ${lane.n} attack rounds${lane.share < 0.5 ? " · most used lane" : ""}</p></div></div>`;
        if (line.label === "Their risk" && risk) return `<div class="player-brief-line player-risk" title="${escapeHtml(original)}"><span class="visually-hidden">${escapeHtml(original)}</span><div class="player-visual" aria-hidden="true"><div class="player-risk-subject"><span class="ability-well" style="background:${abilityColors[readIconKind(risk)]}24">${pictureIcon(readIconKind(risk), 18)}</span><strong>${escapeHtml(risk.title)}</strong></div><div class="player-metric"><span class="player-rate">${formatPercent(risk.k / risk.n)}</span></div><div class="player-bar"><i style="width:${Math.max(0, Math.min(100, 100 * risk.k / risk.n))}%"></i></div><p class="player-metric-meta">${risk.k} of ${risk.n} rounds</p></div></div>`;
        if (line.label === "Today") {
          const parts = splitPlan(line.text);
          return `<p class="player-brief-line player-today" title="${escapeHtml(original)}"><span class="visually-hidden">${escapeHtml(original)}</span><span aria-hidden="true">${parts ? `<span class="plan-condition">${escapeHtml(parts[1])}</span><span class="plan-action">${escapeHtml(parts[2])}</span>` : escapeHtml(line.text)}</span></p>`;
        }
        return `<p class="player-brief-line player-rounds" title="${escapeHtml(original)}"><span class="visually-hidden">${escapeHtml(line.label)} · </span>${escapeHtml(line.text)}</p>`;
      }).join("")}
      ${status ? `<p class="player-status">${escapeHtml(status)}</p>` : ""}
      <div class="player-habit-actions"><button class="outline-button" data-action="print-player" data-player="${index}">Print player</button>${allHabits.length ? `<button class="outline-button" data-action="toggle-player-habits" aria-expanded="${openPlayerHabits.has(player.player)}">Habits</button>${openPlayerHabits.has(player.player) && otherHabits ? `<button class="outline-button" data-action="toggle-all-maps" aria-pressed="${allMapPlayerHabits.has(player.player)}">All maps</button>` : ""}` : ""}</div>
      ${allHabits.length && openPlayerHabits.has(player.player) ? `<div class="player-habits">${visibleHabits(player, map, allMapPlayerHabits.has(player.player)).map((habit) => playerHabit(player, habit, player.habits.indexOf(habit))).join("")}</div>` : ""}
    </article>`;
    }).join("")}</div>`;
  };

  const selectedPlayer = (element: Element): RosterPlayer | undefined => {
    const card = element.closest<HTMLElement>("[data-player-card]");
    return card ? rosterData?.roster[Number(card.dataset.playerCard)] : undefined;
  };

  const selectedPlayerHabit = (element: Element): { player: RosterPlayer; habit: RosterHabit; section: HTMLElement } | undefined => {
    const player = selectedPlayer(element);
    const section = element.closest<HTMLElement>("[data-habit-index]");
    const habit = section && player?.habits[Number(section.dataset.habitIndex)];
    return player && section && habit ? { player, habit, section } : undefined;
  };

  const watchPanel = (item: RecommendationItem, location: "today" | "list"): string => {
    if (!watchPanelOpen || watchPanelLocation !== location || state?.item !== keyForItem(item)) return "";
    const rows = [...(item.watch ?? [])].sort((a, b) => b.date.localeCompare(a.date));
    if (!rows.length) return "";
    return `<section class="watch-panel" aria-labelledby="watch-title">
      <div class="watch-head"><h2 id="watch-title">Rounds to watch</h2><button class="text-button" data-action="close-watch">Close</button></div>
      <div class="watch-list">${groupWatchRounds(showAllWatch ? rows : rows.slice(0, 6)).map((group) => `<section class="watch-match"><h3 class="watch-match-header">${escapeHtml([group[0].opponent ? `vs ${group[0].opponent}` : "", group[0].event, group[0].date.replace(/^(\d{4}-\d{2}-\d{2})T.*/, "$1")].filter(Boolean).join(" · "))}</h3>${group.map((round) => {
        const note = (round.note ?? "").trim().replace(/[.!?]+$/, "");
        const showNote = note && !item.line.toLocaleLowerCase().includes(note.toLocaleLowerCase());
        const reference = formatWatchRound(round, item.feature);
        return `<article class="watch-row">
          <div class="watch-row-main">${escapeHtml(reference.main)}</div>
          ${round.round_start_utc ? `<p class="watch-row-meta">round start ${escapeHtml(round.round_start_utc)} UTC</p>` : ""}
          ${showNote ? `<p class="watch-row-note">${escapeHtml(note)}</p>` : ""}
        </article>`;
      }).join("")}</section>`).join("")}</div>${rows.length > 6 && !showAllWatch ? `<button class="text-button" data-action="show-all-watch">Show all</button>` : ""}
      <button class="watch-brief-button" data-action="brief-from-watch" data-item="${escapeHtml(keyForItem(item))}">Open in player brief</button>
    </section>`;
  };

  const drawSelectedMap = (): void => {
    resizeObserver?.disconnect();
    const canvas = mount?.querySelector<HTMLCanvasElement>("#map-canvas");
    if (!canvas || !mapData) return;
    const highlight = state?.view === "situations" && teamData
      ? { siteShares: Object.fromEntries(siteRanking(sumCells(teamData.situations, state.sit ?? defaultSituation), (state.sit ?? defaultSituation).side).map((site) => [site.site, site.share])) }
      : activeMapHighlight ?? undefined;
    resizeObserver = observeMap(canvas, mapData, highlight);
  };

  // draw() replaces the page's markup, so the control in use is remembered and gets focus back.
  const rememberFocus = (): void => { focusMark = markFocus(mount) ?? focusMark; };
  const render = (): void => {
    if (closingNoteKey && noteEditorKey === closingNoteKey) noteEditorKey = "";
    closingNoteKey = "";
    rememberFocus();
    draw();
    // On a phone the menu scrolls sideways; a redraw must not leave the chosen item out of view.
    const menu = mount.querySelector<HTMLElement>(".side-nav");
    const chosen = menu?.querySelector<HTMLElement>(".side-nav-item.active");
    if (menu && chosen && menu.scrollWidth > menu.clientWidth) {
      menu.scrollLeft += chosen.getBoundingClientRect().left - menu.getBoundingClientRect().left - (menu.clientWidth - chosen.offsetWidth) / 2;
    }
    if (focusMark) returnFocus(mount, focusMark);
    focusMark = null;
  };

  const draw = (): void => {
    if (!mount || !index || !teamData || !mapData || !state) return;
    const team = visibleTeam();
    const maps = team?.maps ?? [];
    const today = selectExportedUseToday(teamData.today, state.team, state.map, coachProfile, [...teamData.utility, ...teamData.weak_spots, ...teamData.attack_plan]);
    const todayContext = `${state.team}|${state.map}`;
    const todayOrder = JSON.stringify(today.map(keyForItem));
    if (todayContext !== lastTodayContext) {
      movedOutItems = [];
      beforeProfileItems = teamData.today;
      beforeProfile = null;
      allMapPlayerHabits.clear();
      allOpponentHabitMaps = false;
      otherOpponentHabits = [];
      loadingOpponentHabits = false;
    } else if (JSON.stringify([coachProfile.prep_first, coachProfile.events, coachProfile.pins]) !== JSON.stringify([lastTodayProfile.prep_first, lastTodayProfile.events, lastTodayProfile.pins])) {
      const currentKeys = new Set(today.map(keyForItem));
      movedOutItems = lastTodayItems.filter((item) => !currentKeys.has(keyForItem(item)));
      beforeProfileItems = lastTodayItems;
      beforeProfile = lastTodayProfile;
    }
    if (todayContext === lastTodayContext && coachProfile !== lastTodayProfile && todayOrder !== lastTodayOrder) {
      state.item = today[0] ? keyForItem(today[0]) : "";
      operatorLayerActive = false;
      watchPanelOpen = false;
      watchPanelLocation = "";
      updateUrl(false);
    }
    lastTodayContext = todayContext;
    lastTodayOrder = todayOrder;
    lastTodayProfile = coachProfile;
    lastTodayItems = today;
    const originalToday = teamData.today;
    const todayPanelItem = today.find((item) => keyForItem(item) === state?.item);
    const hasRoster = Boolean(rosterData?.roster?.length && !teamData.self_scout);
    const currentItemKey = state.item;
    selectedRecommendation = [
      ...teamData.today,
      ...teamData.attack_plan,
      ...teamData.utility,
      ...teamData.weak_spots,
      ...(teamData.habit_items ?? []),
    ].find((item) => keyForItem(item) === currentItemKey && !coachProfile.hidden?.includes(coachKeyFor(item))) ?? null;
    selectedHabit = teamData.habits.find((habit) => keyForHabit(habit) === currentItemKey) ?? null;

    if (currentItemKey && !selectedRecommendation && !selectedHabit) {
      state.item = "";
      state.notice = [state.notice, "Invalid item; selection cleared."].filter(Boolean).join(" ");
      watchPanelOpen = false;
      watchPanelLocation = "";
      updateUrl(false);
    }

    let mapRead: RecommendationItem | undefined;
    if (selectedRecommendation) {
      mapRead = selectedRecommendation;
      activeMapHighlight = selectedRecommendation.layer ? {
        feature: selectedRecommendation.feature,
        ability: selectedRecommendation.ability,
        text: `${formatCardHeadline(selectedRecommendation)} ${selectedRecommendation.line}`,
        site: selectedRecommendation.site,
        layer: selectedRecommendation.layer,
        approach: selectedRecommendation.approach?.zone,
      } : null;
      operatorLayerActive = false;
    } else if (selectedHabit) {
      const selectedHabitTitle = `${selectedHabit.player} holds ${selectedHabit.zone} 15 s after barriers drop`;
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
      mapRead = mapItem;
      activeMapHighlight = mapItem?.layer ? {
        feature: mapItem.feature,
        ability: mapItem.ability,
        text: [formatCardHeadline(mapItem), recommendationDetail(mapItem)].filter(Boolean).join(" "),
        site: mapItem.site,
        layer: mapItem.layer,
        approach: mapItem.approach?.zone,
      } : null;
    }

    const densityCells = activeMapHighlight?.layer?.cells ?? mapData.cells;
    const renderMode = mapRenderMode(densityCells.length);
    const densityValues = densityThresholds(densityCells);
    const densityLabels = densityLegendLabels(densityValues);
    const legendTitle = (["c", "p_util"].includes(activeMapHighlight?.feature ?? "") && mapRead
      ? formatCardHeadline(mapRead).replace(/\s+early$/, "")
      : undefined) ?? activeMapHighlight?.layer?.name
      ?? activeMapHighlight?.layer?.spot?.name
      ?? (operatorLayerActive ? "Operator holder positions" : activeMapHighlight?.text ?? "All player positions");
    const legendUnit = ["c", "p_util"].includes(activeMapHighlight?.feature ?? "") ? "casts" : "rounds";
    const heatDescription: Record<string, string> = {
      c: "heat: this player's early defence utility casts (cast positions)",
      p_util: "heat: this player's early pistol defence utility casts (cast positions)",
      a40: "Heat: opponent defence positions at 40 s in rounds with this light site",
      habit: "Heat: selected opponent's defence positions at 15 s",
      operator: "Heat: opponent Operator holder defence positions at 10–15 s or 30 s",
      p_def: "Heat: opponent defence positions at this site at 20 s in pistol rounds",
      p_att: "Heat: opponent pistol attack plant locations at this site",
      s: "Heat: opponent attack plant locations at this site and buy",
      q: "Heat: selected opponent's positions 10 s after planting at this site",
    };
    const mapMarkerLegend = ["c", "p_util"].includes(activeMapHighlight?.feature ?? "") ? "Cast from: where the player stood when casting" : "Selected position";
    const hasRoute = Boolean(routeCallout(mapData, activeMapHighlight ?? undefined));
    const mapLegend = `<div class="map-legend" aria-label="Map legend"><span class="legend-title">${escapeHtml(legendTitle)}</span><div class="legend-row"><span class="map-key">${escapeHtml(mapMarkerLegend)}</span>${hasRoute ? '<span class="map-key">Route in: most common attacker move into the spot</span>' : ""}<span class="map-key">${escapeHtml(heatDescription[activeMapHighlight?.feature ?? ""] ?? "Background: aggregated player positions; select a read for its layer")}</span><span class="legend-steps">${densityLabels.map((label, step) => `<span class="legend-step"><i style="background:${densityColors[step]}"></i>${label}</span>`).join("")}<span class="legend-unit">${legendUnit}</span></span><span class="map-key">A B C sites</span></div></div>`;
    const ringLabel = activeMapHighlight?.layer?.spot?.name
      ?? (activeMapHighlight?.site ? `Site ${activeMapHighlight.site}` : activeMapHighlight?.zone ?? "");
    const mapLayerName = activeMapHighlight?.layer?.name ?? activeMapHighlight?.feature ?? "";
    if (state.view === "brief") {
      const matchPeriod = formatScopePeriod(teamData.situations?.scope, teamData.data_period);
      const briefGroups = groupTodayItems(selectBriefItems(teamData, state.team, coachProfile));
      const briefItems = briefGroups.map(({ item }) => item);
      const focusKey = search.get("view") === "brief" && search.get("item") && briefItems.some((item) => keyForItem(item) === search.get("item")) ? search.get("item") : null;
      const topItem = briefItems[0];
      const isSelfScout = teamData.self_scout;
      const briefRenderMode = mapRenderMode(topItem?.layer?.cells.length ?? mapData.cells.length);
      const selectedLegend = ["c", "p_util"].includes(topItem?.feature ?? "") ? "Cast from: where the player stood when casting" : "Selected position";
      const briefMapTitle = topItem && ["c", "p_util"].includes(topItem.feature) ? formatCardHeadline(topItem) : topItem?.layer?.name ?? "All player positions";
      const briefRoute = Boolean(topItem && routeCallout(mapData, { feature: topItem.feature, layer: topItem.layer, approach: topItem.approach?.zone }));
      const markers = briefItems.flatMap((item, index) => item.scope !== "other_map" && ["c", "p_util"].includes(item.feature) && item.layer?.spot
        ? [{ number: index + 1, u: item.layer.spot.u, v: item.layer.spot.v }] : []);
      const cards = briefGroups.map(({ item, also }, index) => {
        const baseHeadline = isSelfScout && item.kind !== "utility" ? item.self_headline ?? item.headline : item.headline;
        const otherMap = item.scope === "other_map" && item.map ? featureLabel(item.map) : undefined;
        const headline = `${otherMap ? `${otherMap} · ` : ""}${formatCardHeadline({ ...item, headline: baseHeadline })}`;
        const plan = displayPlan(isSelfScout ? item.self_plan ?? item.plan : item.plan);
        const detail = recommendationDetail(isSelfScout ? { ...item, detail: item.self_headline ?? item.detail } : item);
        const coverage = formatMatchCoverage(item.matches_seen, item.scope === "other_map" ? undefined : teamData?.situations?.scope?.matches, otherMap);
        const note = coachProfile.notes[coachKeyFor(item)];
        const evidence = formatBriefEvidence(item.watch ?? []);
        const [comparison, count] = formatRecommendationStat(item).split(" · ");
        const rate = formatPercent(item.rate);
        const planParts = plan.match(/^(If .+?,\s+)(.+)$/i);
        return `<article class="brief-card${focusKey === keyForItem(item) ? " brief-card-focus" : ""}">
          ${focusKey === keyForItem(item) ? `<span class="brief-focus-tag">From Rounds to watch</span>` : ""}
          <div class="brief-card-heading"><span class="brief-card-number">${index + 1}<span class="visually-hidden">.</span></span> <span class="ability-well" style="background:${abilityColors[readIconKind(item)]}24">${pictureIcon(readIconKind(item), 18)}</span><h3>${escapeHtml(headline)}</h3>${item.agent ? agentBadge(item.agent) : ""}</div>
          <p class="brief-stat"><span class="brief-habit-label">${rateLabel(item)}</span> <span class="brief-rate-line"><span class="brief-rate">${escapeHtml(rate)}</span><span class="brief-comparison">${escapeHtml(comparison.slice(rate.length))}</span></span> <span class="brief-count"><span class="visually-hidden">· </span><span class="brief-count-group">${escapeHtml(count)}</span>${coverage ? ` · <span class="brief-count-group">${escapeHtml(coverage)}</span>` : ""}</span></p>
          <div class="brief-bars" aria-hidden="true"><span>${escapeHtml(teamData!.team)}</span><span class="brief-bar"><i style="width:${Math.max(0, Math.min(100, (item.rate || 0) * 100))}%"></i></span><span>League</span><span class="brief-bar league"><i style="width:${Math.max(0, Math.min(100, (item.league_rate || 0) * 100))}%"></i></span></div>
          ${formatRoute(item, teamData!.team) ? `<p class="utility-route">${escapeHtml(formatRoute(item, teamData!.team))}</p>` : ""}
          ${detail ? `<p>${escapeHtml(detail)}</p>` : ""}
          ${plan ? `<p class="brief-plan">${planParts ? `<span class="plan-condition">${escapeHtml(planParts[1])}</span><span class="plan-action">${escapeHtml(planParts[2])}</span>` : `<span class="plan-action">${escapeHtml(plan)}</span>`}</p>` : ""}
          ${also.map((entry) => `<p class="brief-also">${abilityIcon(entry.ability, 14)}${escapeHtml(formatAlsoItem(entry, isSelfScout))}</p>`).join("")}
          ${evidence.length ? `<p class="brief-evidence">Evidence: ${escapeHtml(evidence.join("; "))}</p>` : ""}
          ${note ? `<p class="brief-coach-note">Note · ${escapeHtml(note)}</p>` : ""}
        </article>`;
      }).join("");
      mount.innerHTML = `<main class="brief-page">
        ${focusKey ? `<button class="text-button brief-back" data-action="back-to-today" data-item="${escapeHtml(focusKey)}">Back to Use today</button>` : ""}
        <header class="brief-header">${appLogo()}<div class="brief-title"><span class="brief-brand">Tested Reads</span><h1>${escapeHtml(teamData.team)} · ${escapeHtml(teamData.map.replace(/[_-]+/g, " ").replace(/\b\w/g, (letter) => letter.toUpperCase()))}</h1></div><p class="selection-period">${escapeHtml(matchPeriod)}</p><button class="brief-print" data-action="print-brief">Print</button></header>
        <div class="brief-layout"><section class="brief-items"><h2>Strongest signals</h2>${cards || `<p>No cards to print for ${escapeHtml(featureLabel(teamData.map))}.</p>`}${coachProfile.situations?.length ? `<div class="brief-situations"><strong>Saved situations</strong>${coachProfile.situations.map(({ name, filter }) => { const sum = sumCells(teamData!.situations, filter); return `<div>${escapeHtml(name)} · ${sum.won} of ${sum.n} rounds${sum.n >= 8 ? ` · ${formatPercent(sum.won / sum.n)}` : ""}</div>`; }).join("")}</div>` : ""}</section>
          <section class="brief-map"><h2>Use today on the map</h2><div class="map-area brief-map-area"><canvas id="brief-map" data-render="${briefRenderMode}" data-route="${briefRoute}" data-markers="${markers.map((marker) => marker.number).join(",")}" aria-label="Use today cast-from markers ${markers.map((marker) => marker.number).join(", ")}" role="img"></canvas><canvas id="brief-map-print" style="display:none" aria-label="Use today cast-from markers ${markers.map((marker) => marker.number).join(", ")}" role="img"></canvas></div><p class="legend-title">${escapeHtml(briefMapTitle)}</p><p class="brief-legend">${markers.length ? `${formatBriefMarkerRange(markers.map((marker) => marker.number))}: cast from, numbered as in the list · ` : ""}${selectedLegend} · heat: relative density · letters: sites</p></section>
        </div>
        <footer class="brief-notice">Official GRID esports data is provided for this hackathon and shown only as aggregates. The repository and the app contain aggregates of this data only. Callout names and the minimap coordinate transform come from the community API valorant-api.com, which is not affiliated with Riot Games. This project isn't endorsed by Riot Games and doesn't reflect the views or opinions of Riot Games or anyone officially involved in producing or managing Riot Games properties. Riot Games, and all associated properties are trademarks or registered trademarks of Riot Games, Inc.</footer>
      </main>`;
      const briefCanvas = mount.querySelector<HTMLCanvasElement>("#brief-map");
      if (briefCanvas) {
        resizeObserver?.disconnect();
        // A4 landscape content width, less the print grid gap, divided by its map fraction.
        resizeObserver = observeMap(briefCanvas, mapData, topItem?.layer ? {
          feature: topItem.feature,
          ability: topItem.ability,
          approach: topItem.approach?.zone,
          text: formatCardHeadline(topItem),
          site: topItem.site,
          layer: topItem.layer,
        } : undefined, markers, mount.querySelector<HTMLCanvasElement>("#brief-map-print") ?? undefined,
        (277 - (briefItems.length >= 2 ? 3 : 5)) * 96 / 25.4 / (briefItems.length === 3 ? 4 : 3));
      }
      if (focusKey) mount.querySelector<HTMLElement>(".brief-card-focus")?.scrollIntoView({ block: "nearest" });
      return;
    }

    const todayTitle = teamData.self_scout ? "What opponents can read about you" : "Use today";
    const todayGroups = groupTodayItems(today);
    const onMapToday = todayGroups.filter(({ item }) => item.scope !== "other_map");
    const otherMapToday = todayGroups.filter(({ item }) => item.scope === "other_map");
    const profileActive = Boolean(coachProfile.prep_first || coachProfile.events.length || coachProfile.pins.length);
    const comparison = [...new Map([...beforeProfileItems, ...today, ...movedOutItems].map((item) => [keyForItem(item), item])).values()];
    const neutralProfile = { ...coachProfile, prep_first: null, events: [], pins: [] };
    const scoreOrder = rankCards(comparison, state.team, state.map, beforeProfile ?? neutralProfile).map(keyForItem);
    const weightedOrder = rankCards(comparison, state.team, state.map, coachProfile).map(keyForItem);
    const reasonForToday = (item: RecommendationItem): Parameters<typeof positionReason>[5] => {
      if (!profileActive) return undefined;
      const key = keyForItem(item);
      const before = beforeProfileItems.findIndex((entry) => keyForItem(entry) === key);
      const after = today.findIndex((entry) => keyForItem(entry) === key);
      const position = before < 0 ? "new" : after < before ? "up" : after > before ? "down" : after === 0 ? "top" : "steady";
      return { position, profileMoved: scoreOrder.indexOf(key) !== weightedOrder.indexOf(key) };
    };
    const renderTodayCard = ({ item, also }: typeof todayGroups[number]): string => todayCard(item, "today", originalToday.indexOf(item) !== today.indexOf(item), reasonForToday(item), also);
    const todayContent = `${onMapToday.length ? `<div class="today-grid on-map-grid" style="--today-columns: ${onMapToday.length}">${onMapToday.map(renderTodayCard).join("")}</div>` : ""}${otherMapToday.length ? `<h2 class="other-maps-heading">From their other maps</h2><div class="today-grid other-map-grid">${otherMapToday.map(renderTodayCard).join("")}</div>` : ""}`;
    const movedOut = movedOutItems.filter((item) => !coachProfile.hidden?.includes(coachKeyFor(item))).map((item) => `<p class="moved-out">Moved out of Use today: ${escapeHtml(formatCardHeadline(item))} · ${escapeHtml(profileActive ? positionReason(item, state!.team, state!.map, coachProfile, true, { position: "out", profileMoved: scoreOrder.indexOf(keyForItem(item)) !== weightedOrder.indexOf(keyForItem(item)) }) : "the original selection was restored")}</p>`).join("");
    const hidden = (coachProfile.hidden ?? []).filter((key) => key.startsWith(`${state!.team}|${state!.map}|`));
    const group = index.groups.vct.some((entry) => entry.slug === state!.team) ? "vct" : "gc";
    const todayTestLink = formatTodayTestLink(index.public_card_test, group);
    const difference = index.headline[group].difference;
    const holder = teamData.operator?.fallback === "all_maps" ? teamData.operator.all_maps?.main_holder : teamData.operator?.main_holder;
    const poolMaps: [string, { played: number; won: number } | null][] = teamProfile?.map_pool
      ? Object.entries(teamProfile.map_pool).sort((a, b) => b[1].played - a[1].played || a[0].localeCompare(b[0]))
      : maps.map((entry) => [entry.map, null]);
    const filter = state.sit ?? defaultSituation;
    const displayMap = state.map.replace(/[_-]+/g, " ").replace(/\b\w/g, (letter) => letter.toUpperCase());
    const situation = sumCells(teamData.situations, filter);
    const league = sumCells(mapData.league_situations?.[group], filter);
    const sites = siteRanking(situation, filter.side);
    // The attack card shows where they plant, so its order follows plants, not the win rate after planting.
    if (filter.side === "attack") sites.sort((a, b) => b.plants - a.plants);
    const labels: Record<string, string> = { side: "Their side", round: "Round", buy: "Buy", score: "Score", ults: "Ultimates ready", attack: "Attack", defence: "Defence", any: "Any", pistol: "Pistol", second: "2nd round", gun: "Gun round", eco: "Eco", force: "Force", full: "Full", ahead: "Ahead", tied: "Tied", behind: "Behind" };
    const visibleAttack = teamData.attack_plan.filter((item) => !coachProfile.hidden?.includes(coachKeyFor(item)));
    const visibleUtility = teamData.utility.filter((item) => !coachProfile.hidden?.includes(coachKeyFor(item)));
    const hasHabits = Boolean(teamData.habits.length || teamData.habit_items?.length || teamData.weak_spots.length || teamData.players.length);
    const pages = [
      { view: "today", title: "Use today", number: String(todayGroups.length), icon: "route", show: Boolean(today.length || hidden.length) },
      { view: "attack", title: "Attack plan", number: String(visibleAttack.length), icon: "route", show: Boolean(visibleAttack.length) },
      { view: "utility", title: "Utility", number: String(visibleUtility.length), icon: "scan", show: Boolean(visibleUtility.length) },
      { view: "habits", title: "Habits", number: String((teamData.habit_items ?? []).filter((item) => !coachProfile.hidden?.includes(coachKeyFor(item))).length + teamData.weak_spots.filter((item) => !coachProfile.hidden?.includes(coachKeyFor(item))).length), icon: "scan", show: hasHabits || maps.length > 1 },
      { view: "players", title: "Players", number: String(rosterData?.roster.length ?? 0), icon: "drone", show: hasRoster },
      { view: "operator", title: "Operator", number: holder && holder.n ? formatPercent(holder.k / holder.n) : "", icon: "scope", show: Boolean(holder) },
      { view: "situations", title: "Situations", number: String(teamData.situations?.cells.reduce((sum, cell) => sum + cell[5], 0) ?? 0), icon: "weak", show: Boolean(teamData.situations?.cells.length) },
      { view: "pool", title: "Map pool", number: String(poolMaps.length), icon: "wall", show: Boolean(poolMaps.length) },
      { view: "brief", title: "Brief", number: "", icon: "camera", show: true },
    ] as const;
    const seriesCount = (index.coverage.vct.series + index.coverage.gc.series).toLocaleString("en-US");
    const roundCount = (index.coverage.vct.rounds + index.coverage.gc.rounds).toLocaleString("en-US");
    const headline = difference === null ? "—" : `${difference >= 0 ? "+" : ""}${(difference * 100).toFixed(1)}pp`;
    const teamCount = index.groups.vct.length + index.groups.gc.length;
    if (!pages.some((page) => page.view === state!.view && page.show)) {
      // The Players page is the Cloud9 roster, so it opens only when the chosen team has nothing of its own.
      const filled = pages.filter((page) => page.show && page.view !== "brief" && (page.view !== "habits" || hasHabits));
      state.view = (filled.find((page) => page.view !== "players") ?? filled[0])?.view ?? "today";
      pickedView = state.view;
      updateUrl(false);
    }
    const scope = state.view === "operator"
      ? teamData.operator?.fallback === "all_maps" ? teamData.operator_all_maps_scope : teamData.operator_scope
      : state.view === "pool" ? teamProfile?.scope
      : state.view === "players" ? rosterData?.scope
      : teamData.situations?.scope;
    const matchPeriod = formatScopePeriod(scope, teamData.data_period);

    mount.innerHTML = `<header class="topbar">
      <div class="brand">${appLogo()}<div><span class="brand-name">Tested Reads</span><strong>Opponent scouting</strong></div></div>
      <div class="topbar-actions"><button class="brief-link" data-action="brief">Brief (PDF)</button><button class="about-link" data-action="about">About the numbers</button><button class="coach-open" data-action="coach-open" aria-expanded="${coachPanelOpen}">Coach</button></div>
    </header>
    ${coachPanel()}
    ${state.notice ? `<p class="notice" role="status">${escapeHtml(state.notice)}</p>` : ""}
    <main>
      <div class="hero"><div class="controls">
        <label><span class="visually-hidden">Team</span>${teamSelect()}<svg class="picker-chevron" aria-hidden="true" viewBox="0 0 24 24"><path d="M6 9l6 6 6-6"/></svg></label>
        <label><span class="visually-hidden">Map</span><select name="map" aria-label="Map">${maps.map((entry) => `<option value="${escapeHtml(entry.map)}" ${entry.map === state?.map ? "selected" : ""}>${escapeHtml(entry.map.replace(/[_-]+/g, " ").replace(/\b\w/g, (letter) => letter.toUpperCase()))}</option>`).join("")}</select><svg class="picker-chevron" aria-hidden="true" viewBox="0 0 24 24"><path d="M6 9l6 6 6-6"/></svg></label>
      </div><p class="selection-period">${escapeHtml(matchPeriod)}</p></div>
      <nav class="side-nav" aria-label="Pages"><div class="side-nav-items">${pages.filter((page) => page.show).map((page) => `<button class="side-nav-item${state!.view === page.view ? " active" : ""}" aria-label="${page.title}${page.view === "operator" && page.number ? `, ${escapeHtml(page.number)} main holder` : ""}" data-action="${page.view === "brief" ? "brief" : "view"}" data-view="${page.view}" ${page.view !== "brief" ? `aria-current="${state!.view === page.view ? "page" : "false"}"` : ""}>${pictureIcon(page.icon, 20)}<span class="side-nav-title">${page.title}</span>${page.view === "operator" && page.number ? `<span class="side-nav-holder"><strong>${escapeHtml(page.number)}</strong><small>main holder</small></span>` : `<strong>${escapeHtml(page.number)}</strong>`}</button>`).join("")}</div><div class="side-nav-summary"><span>${seriesCount} series · ${roundCount} rounds</span><span>${headline} match test · ${teamCount} teams</span></div></nav>
      ${state.view === "today" ? `<div class="kpi-strip" aria-label="Scouting results"><div><strong>${seriesCount}</strong><span>series analysed</span></div><div><strong>${roundCount}</strong><span>rounds</span></div><div><strong class="kpi-highlight">${headline}</strong><span>match test · all utility reads, ${formatCount(index.headline[group].n)} rounds, vs league in each team's latest match · ${group === "gc" ? "Game Changers" : "VCT"}</span></div><div><strong>${teamCount}</strong><span>teams</span></div></div>` : ""}
      <div class="section-heading">
        <p class="visually-hidden">${escapeHtml(teamData.team)} · ${escapeHtml(teamData.map.replace(/[_-]+/g, " ").replace(/\b\w/g, (letter) => letter.toUpperCase()))}</p>${teamData.self_scout ? `<span class="self-scout-tag">Self-scout</span>` : ""}
      </div>
      ${state.view === "today" || state.view === "attack" || state.view === "utility" || state.view === "operator" || state.view === "players" || state.view === "habits" ? `<div class="first-screen-grid">
      ${state.view === "today" ? `<section class="today-section" aria-labelledby="today-title">
        <h1 id="today-title">${todayTitle}</h1>
        ${todayTestLink ? `<p class="today-test-link">${escapeHtml(todayTestLink)}</p>` : ""}
        ${firstVisitQuestion()}
        ${todayContent}
        ${hidden.length ? `<div class="hidden-reads"><button class="text-button" data-action="hidden-toggle">Hidden (${hidden.length}) · ${hiddenOpen ? "Close" : "Show"}</button>${hiddenOpen ? `<ul>${hidden.map((key) => `<li>${escapeHtml(key.split("|").at(-1) ?? "")} <button class="text-button" data-action="coach-hide" data-card-key="${escapeHtml(key)}">Unhide</button></li>`).join("")}</ul>` : ""}</div>` : ""}
        ${movedOut}
        ${todayPanelItem ? watchPanel(todayPanelItem, "today") : ""}
      </section>` : state.view === "attack" || state.view === "utility" ? `<section class="detail-panel panel"><div class="page-content tab-content"><h1>${state.view === "attack" ? "Attack plan" : "Utility"}</h1>${recommendationList(state.view === "attack" ? teamData.attack_plan : teamData.utility, today)}</div></section>` : state.view === "habits" ? `<section class="workspace" aria-label="Opponent analysis"><section class="detail-panel panel" aria-label="Recommendation details"><div class="page-content tab-content">${teamData.weak_spots.length ? `<h2>Weak spots</h2>${recommendationList(teamData.weak_spots, today)}` : ""}<h2>Opponent habits</h2>${habitSection(teamData)}</div></section></section>` : `<section class="detail-panel panel"><div class="page-content tab-content">${state.view === "operator" ? operatorSection(teamData.operator) : rosterData ? rosterSection(rosterData, state.map) : ""}</div></section>`}
        <div class="map-panel panel">
          <div class="panel-heading"><h2>${escapeHtml(teamData.map.replace(/[_-]+/g, " ").replace(/\b\w/g, (letter) => letter.toUpperCase()))}</h2><span>Defence tendencies</span>${mapRead ? `<span class="map-read">${pictureIcon(readIconKind(mapRead), 18)}${escapeHtml(formatCardHeadline(mapRead))}</span>` : ""}</div>
          <div class="map-area"><canvas id="map-canvas" data-layer="${escapeHtml(mapLayerName)}" data-ring="${escapeHtml(ringLabel)}" data-render="${renderMode}" data-route="${hasRoute ? "true" : "false"}" aria-label="Map density with sites and zones" role="img"></canvas></div>
          ${mapLegend}
        </div>
      </div>` : ""}
      ${state.view === "situations" ? `<section class="situations-page"><h1>Situations</h1>
        ${teamData.situations?.scope ? `<p class="scope-meta">${escapeHtml(formatScope(teamData.situations.scope, displayMap))} · ${teamData.situations.scope.defence} defence and ${teamData.situations.scope.attack} attack rounds</p>` : ""}
        <div class="saved-situations">${(coachProfile.situations ?? []).map((saved, i) => `<button class="situation-chip" data-action="situation-load" data-index="${i}">${escapeHtml(saved.name)}</button>`).join("")}<button class="situation-chip" data-action="situation-save" ${(coachProfile.situations?.length ?? 0) >= 8 ? "disabled" : ""}>Save</button></div>
        <div class="situation-filters">${(Object.keys(situationOptions) as (keyof SituationFilter)[]).map((key) => `<div class="filter-row"><span>${labels[key]}</span><div>${situationOptions[key].map((value) => `<button class="situation-chip${filter[key] === value ? " selected" : ""}" data-action="situation-filter" data-dimension="${key}" data-value="${value}" aria-pressed="${filter[key] === value}">${labels[value] ?? value}</button>`).join("")}</div></div>`).join("")}</div>
        <div class="situation-layout"><div class="situation-column"><article class="situation-card"><h2>Their round win rate here</h2><div class="situation-result">${situation.n >= 8 ? `<strong>${formatPercent(situation.won / situation.n)}</strong>` : ""}<span>${situation.n ? `${situation.won} of ${situation.n} rounds` : "No rounds match"}</span></div><div class="comparison-bar"><i style="width:${situation.n ? situation.won / situation.n * 100 : 0}%"></i></div><small>League · ${league.n ? `${league.won} of ${league.n} rounds · ${formatPercent(league.won / league.n)}` : "no rounds match"}</small><div class="comparison-bar league"><i style="width:${league.n ? league.won / league.n * 100 : 0}%"></i></div><div class="situation-metrics"><div><strong>${situation.n ? formatPercent(situation.op / situation.n) : "—"}</strong><span>Operator rounds</span></div><div><strong>${situation.n ? formatPercent(situation.fk / situation.n) : "—"}</strong><span>First kill</span></div><div><strong>${situation.fk ? formatPercent(situation.fk_won / situation.fk) : "—"}</strong><span>Win after first kill</span></div></div></article>
        <article class="situation-card"><h2>${filter.side === "defence" ? "Attack win rate after planting" : "Plant share by site"}</h2>${sites.map((site, i) => `<div class="site-row${i === 0 && site.ranked ? " top-site" : ""}"><div class="site-row-head"><strong>Site ${escapeHtml(site.site)}</strong><strong>${site.plants ? formatPercent(filter.side === "attack" ? site.share : site.rate) : "—"}</strong></div><div class="comparison-bar"><i style="width:${(filter.side === "attack" ? site.share : site.rate) * 100}%"></i></div><small>${site.plants ? `${filter.side === "defence" ? "Attackers" : escapeHtml(teamData!.team)} won ${site.wins} of ${site.plants} rounds after planting ${escapeHtml(site.site)}` : `No plants on ${escapeHtml(site.site)} in these rounds`}</small></div>`).join("")}${filter.side === "defence" ? "<small>ranked by the lower end of the 95% interval</small>" : ""}${sites[0]?.plants ? `<p class="site-after">After planting ${escapeHtml(sites[0].site)}, defuse begun in ${sites[0].defuse_begun} of ${sites[0].plants}, defused ${sites[0].defused}</p>` : ""}</article>
        ${teamProfile?.after_timeout?.n ? `<article class="situation-card"><h2>Right after a timeout</h2><p>${teamProfile.after_timeout.won} of ${teamProfile.after_timeout.n} rounds${teamProfile.league_after_timeout.n >= 8 ? ` · League ${formatPercent(teamProfile.league_after_timeout.won / teamProfile.league_after_timeout.n)}` : ""}</p></article>` : ""}</div><div class="map-panel panel situation-map"><div class="panel-heading"><h2>${escapeHtml(displayMap)}</h2><span>Plant share by site</span></div><div class="map-area"><canvas id="map-canvas" aria-label="Plant share by site" role="img"></canvas></div></div></div></section>` : ""}
      ${state.view === "pool" ? `<section class="pool-page"><h1>Map pool</h1><div class="pool-list">${poolMaps.map(([map, result]) => `<button class="pool-row${map === state!.map ? " selected" : ""}" data-action="pool-map" data-map="${escapeHtml(map)}"><span class="pool-details"><strong class="pool-name">${escapeHtml(map)}</strong>${result ? `<span class="pool-record">${result.played} played · ${result.won} won</span>${teamProfile?.veto ? `<span class="pool-veto"><small>banned ${teamProfile.veto.bans[map] ?? 0}</small><small>picked ${teamProfile.veto.picks[map] ?? 0}</small><span>of ${teamProfile.veto.veto_series} series</span></span>` : ""}` : ""}</span>${result ? `<span class="pool-rate">${result.played ? formatPercent(result.won / result.played) : "—"}<span class="comparison-bar"><i style="width:${result.played ? result.won / result.played * 100 : 0}%"></i></span></span>` : ""}</button>`).join("")}</div><h2>Compositions on ${escapeHtml(displayMap)}</h2><div class="composition-list">${(teamData.comps ?? []).slice(0, 3).map((comp) => `<article class="situation-card"><div>${comp.agents.map((agent) => `${agentBadge(agent)} <span>${escapeHtml(featureLabel(agent))}</span>`).join(" ")}</div><p>${comp.played} played · ${comp.won} won</p></article>`).join("")}</div></section>` : ""}
    </main>
    <footer>GRID official esports data, aggregated · callouts: valorant-api.com · Not endorsed by Riot Games</footer>
    ${coachStore.isPersistent() ? "" : `<p class="storage-note">Ratings are kept for this visit only</p>`}
    ${aboutDialog()}`;
    drawSelectedMap();
    if (watchPanelOpen) mount.querySelector<HTMLElement>(".watch-panel")?.scrollIntoView({ block: "nearest" });
  };

  const loadView = async (): Promise<void> => {
    if (!mount || !index || !state) return;
    const currentRequest = ++requestNumber;
    rememberFocus();
    mount.innerHTML = `<main class="loading-state"><p>Loading opponent data…</p></main>`;
    try {
      const team = visibleTeam();
      if (!team || !state.map) throw new Error("No team map is available");
      const group = index.groups.vct.some((entry) => entry.slug === team.slug) ? "vct" : "gc";
      const rosterPath = index.players?.[group];
      const [nextTeam, nextMap, nextRoster, nextProfile] = await Promise.all([
        loadTeamMap(dataRoot, team.slug, state.map),
        loadMap(dataRoot, state.map),
        rosterPath ? loadRoster(dataRoot, rosterPath).catch(() => null) : Promise.resolve(null),
        fetch(`./${dataRoot}/teams/${team.slug}/profile.json`).then((response) => response.ok ? response.json() as Promise<TeamProfile> : null).catch(() => null),
      ]);
      if (currentRequest !== requestNumber) return;
      const currentMap = state.map;
      const fallbackMaps = new Set((nextRoster?.roster ?? []).map((player) => playerMap(player, currentMap))
        .filter((map): map is string => Boolean(map && map !== currentMap && team.maps.some((entry) => entry.map === map))));
      const fallbackData = await Promise.all([...fallbackMaps].map(async (map) => {
        try {
          return [map, await loadTeamMap(dataRoot, team.slug, map)] as const;
        } catch {
          return null;
        }
      }));
      if (currentRequest !== requestNumber) return;
      teamData = nextTeam;
      mapData = nextMap;
      rosterData = nextRoster;
      teamProfile = nextProfile;
      opponentMaps = { [currentMap]: nextTeam };
      for (const entry of fallbackData) if (entry) opponentMaps[entry[0]] = entry[1];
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
          if (watchPanelOpen && !watchPanelLocation) watchPanelLocation = new URLSearchParams(window.location.search).get("watch") === "1" && state.view === "today" ? "today" : "list";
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
      mount.innerHTML = `<main class="error-state">${appLogo(48)}<h1>Data loading failed</h1><p>Check that the aggregate export is available, then try again.</p><button class="outline-button" data-action="retry">Retry</button></main>`;
    }
  };

  const initialize = async (): Promise<void> => {
    try {
      index = await loadIndex(dataRoot);
      state = parseUrlState(window.location.search, index);
      if (!search.has("tab") && coachProfile.prep_first) {
        state.tab = coachProfile.prep_first === "operator" ? "habits" : coachProfile.prep_first;
        habitView = coachProfile.prep_first === "operator" ? "operator" : "players";
      }
      updateUrl(false);
      await loadView();
    } catch {
      if (mount) {
        mount.innerHTML = `<main class="error-state">${appLogo(48)}<h1>Data loading failed</h1><p>Check the aggregate index, then try again.</p><button class="outline-button" data-action="retry">Retry</button></main>`;
      }
    }
  };

  const closeCoachPanel = (): void => {
    coachPanelOpen = false;
    render();
    mount.querySelector<HTMLElement>('[data-action="coach-open"]')?.focus({ preventScroll: true });
  };
  window.addEventListener("keydown", (event) => {
    if (event.key !== "Escape" || event.isComposing || !coachPanelOpen || mount.querySelector("dialog[open]")) return;
    closeCoachPanel();
  });

  mount.addEventListener("keydown", (event) => {
    const target = event.target;
    if (!(target instanceof HTMLButtonElement) || !target.matches(".side-nav-item")) return;
    if (!["ArrowDown", "ArrowRight", "ArrowUp", "ArrowLeft"].includes(event.key)) return;
    const items = Array.from(mount.querySelectorAll<HTMLButtonElement>(".side-nav-item"));
    const direction = event.key === "ArrowDown" || event.key === "ArrowRight" ? 1 : -1;
    event.preventDefault();
    items[(items.indexOf(target) + direction + items.length) % items.length]?.focus();
  });

  const saveNote = (field: HTMLTextAreaElement): string => {
    const key = field.dataset.cardKey ?? "";
    if (!key) return "";
    coachProfile = setNote(coachProfile, key, field.value);
    coachStore.save(coachProfile);
    exampleProfileActive = false;
    return key;
  };
  // A finished note closes after the click or key press that ended it, so that press still reaches its control.
  const closeNoteLater = (): void => { window.setTimeout(() => { if (closingNoteKey && !mouseHeld) render(); }); };
  window.addEventListener("mousedown", () => { mouseHeld = true; }, true);
  window.addEventListener("mouseup", () => { mouseHeld = false; closeNoteLater(); }, true);

  mount.addEventListener("input", (event) => {
    const target = event.target;
    if (target instanceof HTMLTextAreaElement && target.dataset.action === "coach-note-field") {
      saveNote(target);
      return;
    }
    if (!(target instanceof HTMLInputElement) || target.dataset.action !== "habit-date") return;
    const selection = selectedPlayerHabit(target);
    if (!selection) return;
    const { player, habit, section } = selection;
    const dates = [...new Set(habit.series.map((entry) => entry.date.slice(0, 10)).filter(Boolean))].sort();
    const date = dates[Number(target.value)];
    if (!date) return;
    habitDates.set(habitId(player, habit), date);
    const dateOutput = section.querySelector<HTMLElement>(".habit-date");
    const total = section.querySelector<HTMLElement>(".habit-total");
    if (dateOutput) dateOutput.textContent = date;
    if (total) total.textContent = habitMetric(recomputeUntil(habit.series, date));
    const goal = coachProfile.goals.find((entry) => entry.player === player.player && entry.habit_key === habit.key);
    const comparison = section.querySelector<HTMLElement>(".habit-comparison");
    if (goal && comparison) comparison.innerHTML = goalComparison(habit, goal.target_date, date);
  });

  mount.addEventListener("change", (event) => {
    if (!state || !index) return;
    const target = event.target;
    if (target instanceof HTMLInputElement && target.dataset.action === "goal-date") {
      const selection = selectedPlayerHabit(target);
      if (selection) goalDates.set(habitId(selection.player, selection.habit), target.value);
      return;
    }
    if (target instanceof HTMLTextAreaElement && target.dataset.action === "coach-note-field") {
      closingNoteKey = saveNote(target);
      closeNoteLater();
      return;
    }
    if (target instanceof HTMLInputElement && target.dataset.action === "coach-import-file") {
      const file = target.files?.[0];
      if (!file) return;
      void file.text().then((serialized) => {
        if (!state) return;
        try {
          coachProfile = parseCoachProfile(serialized);
          coachStore.save(coachProfile);
          goalDates.clear();
          coachStore.dismissQuestion();
          exampleProfileActive = false;
          state.notice = "";
        } catch {
          state.notice = "Import failed: not a Tested Reads coach file";
        }
        render();
      });
      return;
    }
    if (!(target instanceof HTMLSelectElement)) return;
    state.notice = "";
    if (target.name === "team") {
      const nextTeam = allTeams().find((entry) => entry.slug === target.value);
      if (!nextTeam || !index) return;
      state.team = nextTeam.slug;
      state.map = openingMap(index, nextTeam);
      leavePickedView();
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
      leavePickedView();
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
    const target = event.target;
    if (!(target instanceof Element)) return;
    if (target.closest(".recommendation-details")) return;
    const button = target.closest<HTMLElement>("[data-action]");
    if (!button) return;
    const action = button.dataset.action;
    if (action === "retry") {
      if (index && state) void loadView();
      else void initialize();
      return;
    }
    if (!state) return;
    if (action === "situation-filter") {
      const dimension = button.dataset.dimension as keyof SituationFilter;
      const value = button.dataset.value;
      if (!dimension || !value || !(situationOptions[dimension] as readonly string[])?.includes(value)) return;
      state.sit = { ...(state.sit ?? defaultSituation), [dimension]: value };
      updateUrl(); render();
    } else if (action === "situation-save") {
      const filter = state.sit ?? defaultSituation;
      const saved = coachProfile.situations ?? [];
      if (saved.length >= 8) return;
      const capitalize = (value: string): string => value.charAt(0).toUpperCase() + value.slice(1);
      const name = [capitalize(filter.side), filter.round !== "any" ? capitalize(filter.round) : "", filter.buy !== "any" ? `${capitalize(filter.buy)} buy` : "", filter.score !== "any" ? capitalize(filter.score) : "", filter.ults !== "any" ? `${filter.ults} ultimates` : ""].filter(Boolean).join(" · ");
      if (!saved.some((entry) => serializeSituation(entry.filter) === serializeSituation(filter))) {
        coachProfile = { ...coachProfile, situations: [...saved, { name, filter: { ...filter } }] };
        coachStore.save(coachProfile);
      }
      render();
    } else if (action === "situation-load") {
      const saved = coachProfile.situations?.[Number(button.dataset.index)];
      if (!saved) return;
      state.sit = { ...saved.filter }; updateUrl(); render();
    } else if (action === "pool-map") {
      const map = button.dataset.map;
      if (!map || !visibleTeam()?.maps.some((entry) => entry.map === map)) return;
      state.map = map; state.item = ""; updateUrl(); void loadView();
    } else if (action === "toggle-player-habits") {
      const player = selectedPlayer(button);
      if (!player) return;
      if (openPlayerHabits.has(player.player)) openPlayerHabits.delete(player.player);
      else {
        openPlayerHabits.add(player.player);
        if (!visibleHabits(player, state.map).length && visibleHabits(player, state.map, true).length) allMapPlayerHabits.add(player.player);
      }
      render();
    } else if (action === "toggle-all-maps") {
      const player = selectedPlayer(button);
      if (!player) return;
      if (allMapPlayerHabits.has(player.player)) allMapPlayerHabits.delete(player.player);
      else allMapPlayerHabits.add(player.player);
      render();
    } else if (action === "toggle-opponent-habit-maps") {
      allOpponentHabitMaps = !allOpponentHabitMaps;
      if (allOpponentHabitMaps && teamData) {
        const team = state.team;
        const map = state.map;
        const maps = (visibleTeam()?.maps ?? []).filter((entry) => entry.map !== map);
        loadingOpponentHabits = true;
        void Promise.all(maps.map((entry) => loadTeamMap(dataRoot, team, entry.map).catch(() => null))).then((results) => {
          if (!state || state.team !== team || state.map !== map) return;
          otherOpponentHabits = results.flatMap((result) => result ? (result.habits ?? []).map((habit) => ({ ...habit, map: result.map })) : []);
          loadingOpponentHabits = false;
          render();
        });
      }
      render();
    } else if (action === "select-habit-map") {
      const map = button.dataset.map;
      if (!map || !visibleTeam()?.maps.some((entry) => entry.map === map)) return;
      state.map = map;
      state.item = button.dataset.item ?? "";
      updateUrl();
      void loadView();
    } else if (action === "set-goal" || action === "remove-goal") {
      const selection = selectedPlayerHabit(button);
      if (!selection) return;
      const { player, habit, section } = selection;
      const goals = coachProfile.goals.filter((goal) => goal.player !== player.player || goal.habit_key !== habit.key);
      if (action === "set-goal") {
        const input = section.querySelector<HTMLInputElement>("[data-action='goal-date']");
        if (!input?.value || !input.checkValidity()) {
          input?.reportValidity();
          return;
        }
        goals.push({ player: player.player, habit_key: habit.key, target_date: input.value, created_at: new Date().toISOString() });
      } else {
        goalDates.delete(habitId(player, habit));
      }
      coachProfile = { ...coachProfile, goals };
      coachStore.save(coachProfile);
      exampleProfileActive = false;
      render();
    } else if (action === "brief") {
      const params = new URLSearchParams({ view: "brief", team: state.team, map: state.map });
      if (dataRoot === "data-fake") params.set("data", "fake");
      window.open(`${window.location.pathname}?${params.toString()}`, "_blank");
    } else if (action === "brief-from-watch" || action === "back-to-today") {
      const item = button.dataset.item;
      if (!item) return;
      const params = new URLSearchParams({ team: state.team, map: state.map, item });
      if (action === "brief-from-watch") params.set("view", "brief");
      else params.set("watch", "1");
      if (dataRoot === "data-fake") params.set("data", "fake");
      window.location.assign(`${window.location.pathname}?${params.toString()}`);
    } else if (action === "print-brief") {
      window.print();
    } else if (action === "print-player") {
      const card = button.closest<HTMLElement>(".roster-card");
      if (!card) return;
      card.classList.add("print-player-target");
      document.body.classList.add("printing-player");
      window.print();
      card.classList.remove("print-player-target");
      document.body.classList.remove("printing-player");
    } else if (action === "about") {
      mount.querySelector<HTMLDialogElement>("#about-dialog")?.showModal();
    } else if (action === "close-about") {
      mount.querySelector<HTMLDialogElement>("#about-dialog")?.close();
    } else if (action === "view") {
      const view = button.dataset.view as ViewId | undefined;
      if (!view || !["today", "attack", "utility", "situations", "pool", "habits", "players", "operator"].includes(view)) return;
      state.view = view;
      pickedView = null;
      state.tab = view === "players" ? "players" : view === "utility" ? "utility" : view === "habits" || view === "operator" ? "habits" : "attack_plan";
      habitView = "players";
      state.item = "";
      watchPanelOpen = false;
      updateUrl();
      render();
    } else if (action === "hidden-toggle") {
      hiddenOpen = !hiddenOpen;
      render();
    } else if (action === "coach-hide") {
      const key = button.dataset.cardKey;
      if (!key) return;
      coachProfile = toggleHidden(coachProfile, key);
      coachStore.save(coachProfile);
      state.item = "";
      watchPanelOpen = false;
      updateUrl(false);
      render();
    } else if (action === "show-all-watch") {
      showAllWatch = true;
      render();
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
      showAllWatch = false;
      watchPanelLocation = button.closest("[data-card-location='today']") ? "today" : "list";
      updateUrl();
      render();
    } else if (action === "close-watch") {
      watchPanelOpen = false;
      watchPanelLocation = "";
      const params = new URLSearchParams(window.location.search);
      params.delete("watch");
      window.history.replaceState(null, "", `${window.location.pathname}?${params.toString()}${window.location.hash}`);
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
    } else if (action === "coach-open") {
      coachPanelOpen = !coachPanelOpen;
      render();
    } else if (action === "coach-close") {
      closeCoachPanel();
    } else if (action === "coach-prep") {
      const choice = button.dataset.prepFirst as PrepFirst | undefined;
      if (!choice || !prepOptions.some(([value]) => value === choice)) return;
      coachProfile = setPrepFirst(coachProfile, choice);
      coachStore.save(coachProfile);
      coachStore.dismissQuestion();
      state.tab = choice === "operator" ? "habits" : choice;
      state.view = choice === "operator" ? "operator" : choice === "habits" || choice === "weak_spots" ? "habits" : "today";
      pickedView = null;
      habitView = "players";
      state.item = "";
      state.notice = "";
      exampleProfileActive = false;
      updateUrl();
      render();
    } else if (action === "coach-skip") {
      coachStore.dismissQuestion();
      render();
    } else if (action === "coach-toggle") {
      const key = button.dataset.cardKey;
      if (!key) return;
      if (openCoachActions.has(key)) openCoachActions.delete(key);
      else openCoachActions.add(key);
      for (const toggle of mount.querySelectorAll<HTMLElement>('[data-action="coach-toggle"]')) {
        if (toggle.dataset.cardKey !== key) continue;
        toggle.setAttribute("aria-expanded", String(openCoachActions.has(key)));
        const actions = toggle.parentElement?.querySelector<HTMLElement>(".coach-card-actions");
        if (actions) actions.hidden = !openCoachActions.has(key);
      }
    } else if (action === "coach-rate") {
      const verdict = button.dataset.verdict as CoachVerdict | undefined;
      const key = button.dataset.cardKey;
      if (!key || !verdict || !["useful", "not_useful", "known"].includes(verdict)) return;
      const allItems = teamData
        ? [...teamData.today, ...teamData.attack_plan, ...teamData.utility, ...teamData.weak_spots, ...(teamData.habit_items ?? [])]
        : [];
      const item = allItems.find((candidate) => coachKeyFor(candidate) === key);
      if (!item) return;
      coachProfile = rateCard(coachProfile, key, cardFacets(item, state.map), verdict, Date.now());
      coachStore.save(coachProfile);
      exampleProfileActive = false;
      render();
    } else if (action === "coach-pin") {
      const key = button.dataset.cardKey;
      if (!key) return;
      coachProfile = togglePin(coachProfile, key);
      coachStore.save(coachProfile);
      exampleProfileActive = false;
      render();
    } else if (action === "coach-note") {
      const key = button.dataset.cardKey;
      if (!key) return;
      noteEditorKey = noteEditorKey === key ? "" : key;
      render();
      if (noteEditorKey) mount.querySelector<HTMLTextAreaElement>(".coach-note-input")?.focus({ preventScroll: true });
    } else if (action === "coach-preset") {
      const preset = COACH_PRESETS[Number(button.dataset.preset)];
      if (!preset) return;
      coachProfile = preset.profile;
      coachStore.save(coachProfile);
      coachStore.dismissQuestion();
      exampleProfileActive = true;
      render();
    } else if (action === "coach-export") {
      const file = new Blob([exportCoachProfile(coachProfile)], { type: "application/json" });
      const url = URL.createObjectURL(file);
      const link = document.createElement("a");
      link.href = url;
      link.download = "tested-reads-coach-v1.json";
      document.body.append(link);
      link.click();
      link.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    } else if (action === "coach-import") {
      mount.querySelector<HTMLInputElement>("[data-action='coach-import-file']")?.click();
    } else if (action === "coach-reset") {
      if (!window.confirm("Reset your coach profile?")) return;
      coachStore.reset();
      coachProfile = coachStore.get();
      goalDates.clear();
      exampleProfileActive = false;
      noteEditorKey = "";
      state.notice = "";
      render();
    }
  });

  window.addEventListener("popstate", () => {
    if (!index) return;
    state = parseUrlState(window.location.search, index);
    pickedView = null;
    watchPanelOpen = Boolean(state.item);
    watchPanelLocation = "";
    void loadView();
  });

  void initialize();
}