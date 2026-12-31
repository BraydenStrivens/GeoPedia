/**
 * Coordinates GeoPedia's hydrated feature-based quiz experience.
 *
 * This component connects a feature quiz to its persisted settings,
 * language-presentation capability, GeoJSON grouping data, saved groups,
 * the group editor, optional GeoGuessr filtering, map interaction state, the
 * unsaved-changes confirmation, and floating quiz panels.
 *
 * Feature-specific orchestration lives here so the shared `QuizMapClient`
 * hydration boundary does not need to understand the internal state or
 * workflows of feature quizzes.
 */

"use client";

import { useEffect, useMemo, useState } from "react";

import FeatureQuizMap from "@/components/map/FeatureQuizMap";
import FeatureQuizPanelControls from "@/components/quiz/controls/feature/FeatureQuizPanelControls";
import {
  type QuizLeaveGuard,
  QuizLeaveGuardContext,
} from "@/components/quiz/overlay/shared/QuizLeaveGuardContext";
import FeatureQuizGroupsPanel from "@/components/quiz/panel/feature/FeatureQuizGroupsPanel";
import FeatureQuizSettingsPanel from "@/components/quiz/panel/feature/FeatureQuizSettingsPanel";
import DiscardChangesModal from "@/components/quiz/panel/feature/shared/DiscardChangesModal";
import { getFeatureAnswers } from "@/maps/labels/feature/featureAnswers";
import type { MapConfig, QuizMapClickBehavior } from "@/maps/types";
import { useActiveQuizGroup } from "@/quiz/groupings/feature/hooks/useActiveQuizGroup";
import { useGroupEditor } from "@/quiz/groupings/feature/hooks/useGroupEditor";
import { useQuizGroupingData } from "@/quiz/groupings/feature/hooks/useQuizGroupingData";
import { useSavedQuizGroups } from "@/quiz/groupings/feature/hooks/useSavedQuizGroups";
import type { SavedQuizGroup } from "@/quiz/groupings/feature/types";
import { useFeatureQuizSettings } from "@/quiz/hooks/useFeatureQuizSettings";
import type { FeatureQuiz } from "@/types/quiz";

/** Selection highlighted on the map outside edit mode: none. */
const NO_HIGHLIGHTED_FEATURES: ReadonlySet<string> =
  new Set<string>();

/** How long the "Groups unavailable during a quiz" message stays visible. */
const GROUPS_BLOCKED_MESSAGE_DURATION_MS = 3000;

/**
 * Props required by the hydrated feature quiz client.
 */
type HydratedFeatureQuizMapClientProps = {
  /** Country containing the quiz and its persisted user state. */
  countryId: string;

  /** Feature quiz displayed and controlled by the map. */
  quiz: FeatureQuiz;

  /** Geographic configuration rendered by the feature quiz map. */
  mapConfig: MapConfig;
};

/**
 * Coordinates a hydrated GeoJSON feature-based quiz and its surrounding UI.
 *
 * @param props - Feature quiz client properties.
 * @param props.countryId - Country used to identify persisted quiz data.
 * @param props.quiz - Feature quiz definition.
 * @param props.mapConfig - Geographic configuration rendered by the map.
 * @returns The hydrated feature quiz map and its floating controls.
 */
export default function HydratedFeatureQuizMapClient({
  countryId,
  quiz,
  mapConfig,
}: HydratedFeatureQuizMapClientProps) {
  /** Persisted settings belonging specifically to this feature quiz. */
  const { settings, setSettings } = useFeatureQuizSettings(
    countryId,
    quiz.id,
  );

  /**
   * Whether this feature quiz provides at least one distinct native-language
   * answer display.
   *
   * Language selection is a capability of the complete quiz rather than the
   * currently active group, so filtering or grouping does not cause the setting
   * to appear or disappear.
   */
  const hasNativeDisplays = useMemo(
    () =>
      quiz.questions.some(
        (question) =>
          question.nativeDisplay !== undefined &&
          question.nativeDisplay !==
            (question.display ?? question.answer),
      ),
    [quiz.questions],
  );

  /** Loads the feature quiz's GeoJSON for React-side grouping logic. */
  const { featureCollection } = useQuizGroupingData(
    mapConfig.geojsonUrl,
  );

  /**
   * Whether the current feature quiz should include only geographic features
   * available in GeoGuessr.
   *
   * This filter is independent of the active quiz group, allowing it to combine
   * with Full Quiz, property groups, saved groups, and manual groups.
   *
   * Available for any quiz whose GeoJSON has a boolean `geoguessr` property.
   */
  const [isGeoGuessrOnly, setIsGeoGuessrOnly] = useState(false);

  /**
   * Owns the group currently applied to the feature quiz and derives its
   * geographic feature and question subsets.
   */
  const {
    activeGroup,
    resolvedGroup,
    activeQuiz,
    applyGroup,
    resetToFullQuiz,
  } = useActiveQuizGroup({
    quiz,
    mapConfig,
    featureCollection,
  });

  /**
   * Stable map feature IDs of features with GeoGuessr coverage.
   *
   * The GeoGuessr flag is stored directly on the GeoJSON features: countries
   * included in GeoGuessr on the world map, and features with official
   * Street View coverage on country maps
   * (scripts/countries/.../geoguessr-coverage). Maps without that property naturally
   * produce an empty set and therefore do not expose GeoGuessr-only
   * filtering behavior.
   */
  const geoGuessrFeatureIds = useMemo(() => {
    const featureIds = new Set<string>();

    if (!featureCollection || !mapConfig.promoteId) {
      return featureIds;
    }

    for (const feature of featureCollection.features) {
      if (feature.properties?.geoguessr !== true) {
        continue;
      }

      const featureId = feature.properties?.[mapConfig.promoteId];

      if (
        typeof featureId === "string" ||
        typeof featureId === "number"
      ) {
        featureIds.add(String(featureId));
      }
    }

    return featureIds;
  }, [featureCollection, mapConfig.promoteId]);

  /**
   * Quiz answer values belonging to GeoGuessr-enabled geographic features.
   *
   * Question answers are matched using the quiz's configured answer property
   * rather than assuming the map feature ID is also the quiz answer.
   */
  const geoGuessrAnswers = useMemo(() => {
    const answers = new Set<string>();

    if (!featureCollection) {
      return answers;
    }

    for (const feature of featureCollection.features) {
      if (feature.properties?.geoguessr !== true) {
        continue;
      }

      const featureValue = feature.properties?.[quiz.answerProperty];

      const featureAnswers = getFeatureAnswers(featureValue);

      for (const answer of featureAnswers) {
        answers.add(answer);
      }
    }

    return answers;
  }, [featureCollection, quiz.answerProperty]);

  /** Loads and persists user-created groups belonging to this feature quiz. */
  const { savedGroups, saveGroup, updateGroup, deleteGroup } =
    useSavedQuizGroups(countryId, quiz.id);

  /**
   * Owns the group being created or edited, its workflow, and which saved
   * group is active.
   */
  const editor = useGroupEditor({
    savedGroups,
    saveGroup,
    updateGroup,
    deleteGroup,
    activeGroup,
    applyGroup,
    resetToFullQuiz,
  });

  const { isEditing } = editor;

  /**
   * Feature quiz definition actually supplied to the interactive map.
   *
   * Edit mode always shows the complete quiz so features outside the group
   * can be added. Otherwise the active group is used. GeoGuessr Only then acts
   * as a second independent filter.
   */
  const filteredActiveQuiz = useMemo(() => {
    const baseQuiz = isEditing ? quiz : activeQuiz;

    if (!isGeoGuessrOnly) {
      return baseQuiz;
    }

    return {
      ...baseQuiz,

      questions: baseQuiz.questions.filter((question) =>
        geoGuessrAnswers.has(String(question.answer)),
      ),
    };
  }, [
    isEditing,
    quiz,
    activeQuiz,
    isGeoGuessrOnly,
    geoGuessrAnswers,
  ]);

  /**
   * Edit mode replaces normal feature quiz clicking with selection.
   */
  const mapClickBehavior: QuizMapClickBehavior = isEditing
    ? "select"
    : "quiz";

  /**
   * Feature IDs rendered by the map for the current group and optional
   * GeoGuessr Only filter.
   *
   * Without GeoGuessr filtering, Full Quiz and edit mode use `null` so
   * MapLibre removes all grouping filters. When GeoGuessr Only is enabled, an
   * explicit feature set is always supplied because non-GeoGuessr countries
   * must be removed.
   */
  const activeFeatureIds = useMemo(() => {
    const showsEveryFeature =
      isEditing || activeGroup.type === "full";

    if (!isGeoGuessrOnly) {
      return showsEveryFeature
        ? null
        : Array.from(resolvedGroup?.featureIds ?? []);
    }

    if (showsEveryFeature) {
      return Array.from(geoGuessrFeatureIds);
    }

    /* Groups are intersected with the GeoGuessr feature set. */
    return Array.from(resolvedGroup?.featureIds ?? []).filter(
      (featureId) => geoGuessrFeatureIds.has(String(featureId)),
    );
  }, [
    isEditing,
    activeGroup,
    resolvedGroup,
    isGeoGuessrOnly,
    geoGuessrFeatureIds,
  ]);

  /**
   * Whether the inactive feature quiz is currently displaying its normal Show
   * Answers view.
   *
   * Entering edit mode leaves this view, because edit mode has its own answer
   * label control.
   */
  const [isShowingAnswers, setIsShowingAnswers] = useState(false);

  /** Whether answer labels are displayed on the map while editing a group. */
  const [showEditorAnswers, setShowEditorAnswers] = useState(true);

  /** Controls whether the feature quiz Settings panel is currently visible. */
  const [isSettingsOpen, setIsSettingsOpen] = useState(false);

  /** Controls whether the feature quiz Groups panel is currently visible. */
  const [isGroupsOpen, setIsGroupsOpen] = useState(false);

  /** Whether the feature quiz is currently running on the map. */
  const [isQuizRunning, setIsQuizRunning] = useState(false);

  /** Whether the user is being told why feature Groups cannot be opened. */
  const [isGroupsBlockedMessageOpen, setIsGroupsBlockedMessageOpen] =
    useState(false);

  /** Hides the "Groups unavailable" message after 3 seconds. */
  useEffect(() => {
    if (!isGroupsBlockedMessageOpen) {
      return;
    }

    const timeoutId = window.setTimeout(
      () => setIsGroupsBlockedMessageOpen(false),
      GROUPS_BLOCKED_MESSAGE_DURATION_MS,
    );

    return () => window.clearTimeout(timeoutId);
  }, [isGroupsBlockedMessageOpen]);

  /**
   * Action waiting for the user to confirm discarding unsaved group changes.
   *
   * While set, the discard-changes modal is shown.
   */
  const [pendingLeaveAction, setPendingLeaveAction] = useState<
    (() => void) | null
  >(null);

  const { hasUnsavedChanges } = editor;

  /**
   * Asks the browser to confirm closing or reloading the tab while the group
   * editor holds unsaved changes.
   */
  useEffect(() => {
    if (!hasUnsavedChanges) {
      return;
    }

    function handleBeforeUnload(event: BeforeUnloadEvent): void {
      event.preventDefault();
    }

    window.addEventListener("beforeunload", handleBeforeUnload);

    return () =>
      window.removeEventListener("beforeunload", handleBeforeUnload);
  }, [hasUnsavedChanges]);

  /**
   * Runs an action that would discard the open group, asking first when it
   * holds unsaved changes.
   *
   * @param action - Action to run once confirmed.
   */
  function requestLeave(action: () => void): void {
    if (!hasUnsavedChanges) {
      action();

      return;
    }

    /* Wrapped so React stores the function instead of calling it. */
    setPendingLeaveAction(() => action);
  }

  /** Runs the pending action, discarding the unsaved changes. */
  function discardChanges(): void {
    const action = pendingLeaveAction;

    setPendingLeaveAction(null);

    action?.();
  }

  /** Closes the confirmation and keeps editing. */
  function keepEditing(): void {
    setPendingLeaveAction(null);
  }

  /** Leave guard used by the overlay's back link. */
  const leaveGuard: QuizLeaveGuard = {
    hasUnsavedChanges,
    requestLeave,
  };

  /**
   * Prepares the map for edit mode, then runs the editor action entering it.
   *
   * Normal Show Answers is closed because edit mode provides its own answer
   * label control, which starts visible.
   *
   * @param enterEditing - Editor action that enters edit mode.
   */
  function startEditing(enterEditing: () => void): void {
    setIsShowingAnswers(false);
    setShowEditorAnswers(true);

    enterEditing();
  }

  /** Starts a new group. */
  function createGroup(): void {
    requestLeave(() => startEditing(editor.createGroup));
  }

  /** Enters edit mode for the open group or the active saved group. */
  function beginEditing(): void {
    startEditing(editor.beginEditing);
  }

  /**
   * Activates or deactivates a saved group.
   *
   * @param group - Saved group selected by the user.
   */
  function toggleSavedGroup(group: SavedQuizGroup): void {
    requestLeave(() => editor.toggleSavedGroup(group));
  }

  /** Restores Full Quiz. */
  function useFullQuiz(): void {
    requestLeave(editor.restoreFullQuiz);
  }

  /**
   * Toggles the normal inactive feature quiz Show Answers view.
   */
  function toggleShowAnswers(): void {
    setIsShowingAnswers((wasShowingAnswers) => !wasShowingAnswers);
  }

  /**
   * Opens or closes the feature quiz Settings panel.
   */
  function toggleSettingsPanel(): void {
    setIsSettingsOpen((wasOpen) => !wasOpen);
  }

  /**
   * Opens or closes the feature quiz Groups panel.
   *
   * Grouping changes are blocked while a quiz is running because changing the
   * active feature and question subsets during an attempt would invalidate the
   * current quiz state.
   */
  function toggleGroupsPanel(): void {
    if (isQuizRunning) {
      setIsGroupsBlockedMessageOpen(true);

      return;
    }

    setIsGroupsBlockedMessageOpen(false);

    setIsGroupsOpen((wasOpen) => !wasOpen);
  }

  /**
   * Synchronizes the feature map's quiz-running state with the surrounding UI.
   *
   * Starting a quiz automatically closes the Groups panel because changing the
   * active grouping while a quiz is underway could invalidate its question and
   * feature state.
   *
   * @param isRunning - Whether the feature quiz is currently in progress.
   */
  function handleQuizRunningChange(isRunning: boolean): void {
    setIsQuizRunning(isRunning);

    if (!isRunning) {
      return;
    }

    setIsGroupsOpen(false);
    setIsGroupsBlockedMessageOpen(false);
  }

  return (
    <QuizLeaveGuardContext.Provider value={leaveGuard}>
      <div className="relative h-full w-full">
        {/* Interactive feature quiz map */}
        <FeatureQuizMap
          mapConfig={mapConfig}
          quiz={filteredActiveQuiz}
          quizSettings={settings}
          areInactiveQuizActionsDisabled={isEditing}
          clickBehavior={mapClickBehavior}
          activeFeatureIds={activeFeatureIds}
          onFeatureSelect={editor.toggleFeature}
          manualSelectedFeatureIds={
            isEditing
              ? editor.selectedFeatureIds
              : NO_HIGHLIGHTED_FEATURES
          }
          showManualSelectionAnswers={isEditing && showEditorAnswers}
          isShowingAnswers={isShowingAnswers}
          onToggleShowAnswers={toggleShowAnswers}
          onQuizRunningChange={handleQuizRunningChange}
        />

        {/* Floating feature quiz Settings and Groups controls */}
        <FeatureQuizPanelControls
          isSettingsOpen={isSettingsOpen}
          isGroupsOpen={isGroupsOpen}
          isGroupsBlockedMessageOpen={isGroupsBlockedMessageOpen}
          onToggleSettings={toggleSettingsPanel}
          onToggleGroups={toggleGroupsPanel}
          onCloseGroupsBlockedMessage={() =>
            setIsGroupsBlockedMessageOpen(false)
          }
          settingsPanel={
            <FeatureQuizSettingsPanel
              settings={settings}
              hasNativeDisplays={hasNativeDisplays}
              onChange={setSettings}
            />
          }
          groupsPanel={
            <FeatureQuizGroupsPanel
              quiz={quiz}
              promoteId={mapConfig.promoteId}
              featureCollection={featureCollection}
              activeGroup={activeGroup}
              savedGroups={savedGroups}
              editor={editor}
              isGeoGuessrOnly={isGeoGuessrOnly}
              geoGuessrFeatureIds={geoGuessrFeatureIds}
              showEditorAnswers={showEditorAnswers}
              onToggleEditorAnswers={() =>
                setShowEditorAnswers((wasShowing) => !wasShowing)
              }
              onGeoGuessrOnlyChange={setIsGeoGuessrOnly}
              onUseFullQuiz={useFullQuiz}
              onToggleSavedGroup={toggleSavedGroup}
              onCreateGroup={createGroup}
              onEdit={beginEditing}
            />
          }
        />

        {/* Unsaved-changes confirmation */}
        {pendingLeaveAction && (
          <DiscardChangesModal
            onDiscard={discardChanges}
            onKeepEditing={keepEditing}
          />
        )}
      </div>
    </QuizLeaveGuardContext.Provider>
  );
}
