/**
 * Displays GeoPedia's feature quiz Groups panel.
 *
 * The panel shows:
 *
 * - Full Quiz, with the optional GeoGuessr Only filter.
 * - Saved groups, which can be activated or opened for editing.
 * - The group editor, for creating and editing groups of features.
 *
 * Group state lives in `useGroupEditor`, owned by the quiz client so the map
 * can share the selection. The client also wraps actions that would discard
 * unsaved work with a confirmation.
 */

"use client";

import { useMemo, useRef, useState } from "react";

import type { GroupEditor } from "@/quiz/groupings/feature/hooks/useGroupEditor";
import type { QuizGroupingFeatureCollection } from "@/quiz/groupings/feature/hooks/useQuizGroupingData";
import type {
  ActiveQuizGroup,
  SavedQuizGroup,
} from "@/quiz/groupings/feature/types";
import type { FeatureQuiz } from "@/types/quiz";

import GroupEditorSection from "./sections/editor/GroupEditorSection";
import FullQuizSection from "./sections/FullQuizSection";
import SavedGroupsSection from "./sections/SavedGroupsSection";

/**
 * Props required by the quiz Groups panel.
 */
type FeatureQuizGroupsPanelProps = {
  /** Complete feature quiz definition with optional grouping configuration. */
  quiz: FeatureQuiz;

  /** GeoJSON property containing each feature's stable map ID. */
  promoteId?: string;

  /** Loaded GeoJSON used by the group editor. */
  featureCollection: QuizGroupingFeatureCollection | null;

  /** Group currently applied to the quiz. */
  activeGroup: ActiveQuizGroup;

  /** Groups saved for this quiz. */
  savedGroups: SavedQuizGroup[];

  /** Group editor state and controls. */
  editor: GroupEditor;

  /** Whether GeoGuessr Only filtering is enabled. */
  isGeoGuessrOnly: boolean;

  /** Feature IDs of features with GeoGuessr coverage. */
  geoGuessrFeatureIds: ReadonlySet<string>;

  /** Whether answer labels are shown on the map while editing. */
  showEditorAnswers: boolean;

  /** Toggles answer labels while editing. */
  onToggleEditorAnswers: () => void;

  /** Enables or disables GeoGuessr Only filtering. */
  onGeoGuessrOnlyChange: (isEnabled: boolean) => void;

  /** Restores Full Quiz (asks first when there are unsaved changes). */
  onUseFullQuiz: () => void;

  /** Activates or deactivates a saved group (asks first when needed). */
  onToggleSavedGroup: (group: SavedQuizGroup) => void;

  /** Starts a new group (asks first when needed). */
  onCreateGroup: () => void;

  /** Enters edit mode for the open or active saved group. */
  onEdit: () => void;
};

/**
 * Displays the Groups sidebar.
 *
 * @param props - Quiz data, group state, and callbacks.
 * @returns The complete Groups panel.
 */
export default function FeatureQuizGroupsPanel({
  quiz,
  promoteId,
  featureCollection,
  activeGroup,
  savedGroups,
  editor,
  isGeoGuessrOnly,
  geoGuessrFeatureIds,
  showEditorAnswers,
  onToggleEditorAnswers,
  onGeoGuessrOnlyChange,
  onUseFullQuiz,
  onToggleSavedGroup,
  onCreateGroup,
  onEdit,
}: FeatureQuizGroupsPanelProps) {
  /** Scrollable Groups panel element. */
  const groupsPanelScrollRef = useRef<HTMLDivElement>(null);

  /** ID of the saved group whose description is expanded. */
  const [expandedDescriptionGroupId, setExpandedDescriptionGroupId] =
    useState<string | null>(null);

  /**
   * Whether the loaded map data provides GeoGuessr eligibility information.
   *
   * The GeoGuessr Only control is hidden for quizzes whose data does not
   * define the `geoguessr` property.
   */
  const supportsGeoGuessrFilter = useMemo(
    () =>
      featureCollection?.features.some(
        (feature) =>
          typeof feature.properties?.geoguessr === "boolean",
      ) ?? false,
    [featureCollection],
  );

  /**
   * Smoothly scrolls the Groups panel to its bottom, where the group editor
   * opens.
   *
   * requestAnimationFrame waits until React has committed the newly revealed
   * content before measuring the panel's scroll height.
   */
  function scrollGroupsPanelToBottom(): void {
    requestAnimationFrame(() => {
      const groupsPanel = groupsPanelScrollRef.current;

      groupsPanel?.scrollTo({
        top: groupsPanel.scrollHeight,
        behavior: "smooth",
      });
    });
  }

  /**
   * Opens or closes a saved group's description.
   *
   * @param groupId - ID of the saved group whose description should toggle.
   */
  function toggleSavedGroupDescription(groupId: string): void {
    setExpandedDescriptionGroupId((currentGroupId) =>
      currentGroupId === groupId ? null : groupId,
    );
  }

  /** Starts a new group and scrolls to the editor. */
  function createGroup(): void {
    onCreateGroup();

    scrollGroupsPanelToBottom();
  }

  /** Enters edit mode and scrolls to the editor. */
  function edit(): void {
    onEdit();

    scrollGroupsPanelToBottom();
  }

  return (
    <div
      className="
        max-h-[calc(100vh-9.5rem)] w-80 overflow-hidden
        rounded-xl border border-border
        bg-surface/95 shadow-lg backdrop-blur-md
      "
    >
      {/* Scrollable Groups panel content */}
      <div
        ref={groupsPanelScrollRef}
        className="
          panel-scrollbar-hidden
          max-h-[calc(100vh-9.5rem)] overflow-y-auto overscroll-contain
          px-5 py-4
        "
      >
        {/* Panel heading */}
        <div className="mb-4 border-b border-brand-muted pb-3">
          <h2 className="text-base font-bold text-text">Groups</h2>

          <p className="mt-1 text-xs leading-relaxed text-text-secondary">
            Practice part of a quiz at a time by limiting the map and
            question set to a smaller group.
          </p>
        </div>

        {/* Full Quiz */}
        <FullQuizSection
          isActive={
            activeGroup.type === "full" && editor.session === null
          }
          isGeoGuessrOnly={isGeoGuessrOnly}
          supportsGeoGuessrFilter={supportsGeoGuessrFilter}
          onUseFullQuiz={onUseFullQuiz}
          onGeoGuessrOnlyChange={onGeoGuessrOnlyChange}
        />

        {/* Saved Groups */}
        <SavedGroupsSection
          savedGroups={savedGroups}
          activeSavedGroupId={editor.activeSavedGroupId}
          openDescriptionGroupId={expandedDescriptionGroupId}
          onToggleGroup={onToggleSavedGroup}
          onToggleDescription={toggleSavedGroupDescription}
        />

        {/* Group editor */}
        <GroupEditorSection
          quiz={quiz}
          promoteId={promoteId}
          featureCollection={featureCollection}
          visibleFeatureIds={
            isGeoGuessrOnly ? geoGuessrFeatureIds : null
          }
          editor={editor}
          showAnswers={showEditorAnswers}
          onToggleShowAnswers={onToggleEditorAnswers}
          onCreateGroup={createGroup}
          onEdit={edit}
        />
      </div>
    </div>
  );
}
