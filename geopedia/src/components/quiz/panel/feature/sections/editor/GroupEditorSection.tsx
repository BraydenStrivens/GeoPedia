/**
 * Displays GeoPedia's feature quiz group editor.
 *
 * A group is a set of features. Features are added by clicking them on the
 * map or, for quizzes with grouping properties, through rows of property
 * values (regions, prefixes, ...) with three-state checkboxes and dropdowns of
 * their features. Rows only organise the selection: switching the property
 * re-derives them from the same set of features.
 *
 * Workflow state lives in `useGroupEditor`; this section renders it.
 */

"use client";

import { useMemo, useState } from "react";

import type { GroupEditor } from "@/quiz/groupings/feature/hooks/useGroupEditor";
import type { QuizGroupingFeatureCollection } from "@/quiz/groupings/feature/hooks/useQuizGroupingData";
import {
  compareFeatureLabels,
  getGroupEditorFeatures,
  getGroupEditorRows,
} from "@/quiz/groupings/feature/utils/groupEditorItems";
import type { FeatureQuiz } from "@/types/quiz";

import GroupEditorActions from "./GroupEditorActions";
import GroupEditorFeatureList from "./GroupEditorFeatureList";
import GroupEditorRows from "./GroupEditorRows";

/** Feature count above which the search box is shown. */
const SEARCH_THRESHOLD = 10;

/**
 * Props required by the group editor section.
 */
type GroupEditorSectionProps = {
  /** Complete quiz, providing grouping properties and labels. */
  quiz: FeatureQuiz;

  /** GeoJSON property containing each feature's stable map ID. */
  promoteId?: string;

  /** Loaded GeoJSON used to build rows and labels. */
  featureCollection: QuizGroupingFeatureCollection | null;

  /**
   * Features that may be shown and selected, or `null` for all features.
   * GeoGuessr Only limits this to features with GeoGuessr coverage.
   */
  visibleFeatureIds: ReadonlySet<string> | null;

  /** Group editor state and controls. */
  editor: GroupEditor;

  /** Whether answer labels are shown on the map while editing. */
  showAnswers: boolean;

  /** Toggles answer labels while editing. */
  onToggleShowAnswers: () => void;

  /** Starts a new group (asks first when there are unsaved changes). */
  onCreateGroup: () => void;

  /** Enters edit mode for the open or active saved group. */
  onEdit: () => void;
};

/**
 * Displays the group editor: Create Group, or the open group's selection
 * and workflow buttons.
 *
 * @param props - Quiz data, editor state, and callbacks.
 * @returns The group editor section.
 */
export default function GroupEditorSection({
  quiz,
  promoteId,
  featureCollection,
  visibleFeatureIds,
  editor,
  showAnswers,
  onToggleShowAnswers,
  onCreateGroup,
  onEdit,
}: GroupEditorSectionProps) {
  const groupingProperties = useMemo(
    () => quiz.grouping?.properties ?? [],
    [quiz.grouping],
  );

  /** Grouping property whose rows are shown. Kept while the panel is open. */
  const [selectedPropertyName, setSelectedPropertyName] = useState<
    string | null
  >(groupingProperties[0]?.property ?? null);

  const [searchQuery, setSearchQuery] = useState("");

  const selectedProperty =
    groupingProperties.find(
      (groupingProperty) =>
        groupingProperty.property === selectedPropertyName,
    ) ??
    groupingProperties[0] ??
    null;

  /** Display items for every feature in the quiz. */
  const features = useMemo(
    () =>
      featureCollection
        ? getGroupEditorFeatures(featureCollection, promoteId, quiz)
        : new Map(),
    [featureCollection, promoteId, quiz],
  );

  /** Features that may be shown and selected. */
  const availableFeatureIds = useMemo(() => {
    const featureIds = Array.from(features.keys());

    return new Set(
      visibleFeatureIds
        ? featureIds.filter((featureId) =>
            visibleFeatureIds.has(featureId),
          )
        : featureIds,
    );
  }, [features, visibleFeatureIds]);

  /** Rows of the open grouping property. */
  const rows = useMemo(
    () =>
      featureCollection && selectedProperty
        ? getGroupEditorRows(
            featureCollection,
            promoteId,
            selectedProperty,
            features,
            availableFeatureIds,
          )
        : [],
    [
      featureCollection,
      promoteId,
      selectedProperty,
      features,
      availableFeatureIds,
    ],
  );

  const { selectedFeatureIds, session, isEditing } = editor;

  /** Selected features that are currently visible. */
  const selectedVisibleCount = useMemo(() => {
    let count = 0;

    for (const featureId of selectedFeatureIds) {
      if (availableFeatureIds.has(featureId)) {
        count += 1;
      }
    }

    return count;
  }, [selectedFeatureIds, availableFeatureIds]);

  /** Selected features for the flat list, sorted and searched. */
  const listedFeatureIds = useMemo(() => {
    if (selectedProperty) {
      return [];
    }

    const query = searchQuery.trim().toLocaleLowerCase();

    return Array.from(selectedFeatureIds)
      .filter((featureId) => availableFeatureIds.has(featureId))
      .filter(
        (featureId) =>
          !query ||
          (features.get(featureId)?.label ?? "")
            .toLocaleLowerCase()
            .includes(query),
      )
      .sort(compareFeatureLabels(features));
  }, [
    selectedProperty,
    searchQuery,
    selectedFeatureIds,
    availableFeatureIds,
    features,
  ]);

  const canSelectAll =
    selectedVisibleCount < availableFeatureIds.size;
  const canDeselectAll = selectedFeatureIds.size > 0;

  /** Selects every visible feature. */
  function selectAll(): void {
    editor.addFeatures(availableFeatureIds);
  }

  /** Clears the whole selection. */
  function deselectAll(): void {
    editor.removeFeatures(Array.from(selectedFeatureIds));
  }

  const showSearch = selectedProperty
    ? availableFeatureIds.size > SEARCH_THRESHOLD
    : selectedVisibleCount > SEARCH_THRESHOLD;

  return (
    <section className="pt-4">
      {/* Section title */}
      <h3 className="mb-2 text-sm font-semibold text-text">
        {session?.kind === "saved"
          ? "Edit Group"
          : session?.kind === "new"
            ? "New Group"
            : "Create Group"}
      </h3>

      {!session ? (
        /* No group open */
        <>
          <p className="text-xs leading-relaxed text-text-secondary">
            {selectedProperty
              ? "Create a custom group by selecting features on the map or by checking groups of features."
              : "Create a custom group by selecting features on the map."}
          </p>

          <div className="mt-3 flex gap-2">
            {editor.activeSavedGroupId && (
              <button
                type="button"
                onClick={onEdit}
                className="
                  flex-1 rounded-lg border border-brand
                  bg-button px-3 py-2
                  text-sm font-semibold text-button-text
                  transition-colors
                  hover:border-brand-hover-strong hover:bg-button-hover
                  focus-visible:outline-none focus-visible:ring-2
                  focus-visible:ring-focus
                "
              >
                Edit
              </button>
            )}

            <button
              type="button"
              onClick={onCreateGroup}
              className="
                flex-1 rounded-lg border border-brand
                bg-button px-3 py-2
                text-sm font-semibold text-button-text
                transition-colors
                hover:border-brand-hover-strong hover:bg-button-hover
                focus-visible:outline-none focus-visible:ring-2
                focus-visible:ring-focus
              "
            >
              Create Group
            </button>
          </div>
        </>
      ) : (
        /* Open group */
        <>
          {/* Selection summary */}
          <p className="text-xs font-medium text-text-secondary">
            {selectedVisibleCount.toLocaleString()} /{" "}
            {availableFeatureIds.size.toLocaleString()} features
          </p>

          {/* Show Answers toggle */}
          {isEditing && (
            <button
              type="button"
              onClick={onToggleShowAnswers}
              aria-pressed={showAnswers}
              className="
                mt-3 flex w-full items-center justify-between
                text-left
                focus-visible:outline-none focus-visible:ring-2
                focus-visible:ring-focus
              "
            >
              <span className="text-sm font-medium text-text">
                Show Answers
              </span>

              <span
                className={[
                  "h-4 w-4 shrink-0 rounded-full border-2",
                  "transition-colors",
                  showAnswers
                    ? [
                        "border-selected-control bg-selected-control",
                        "hover:border-selected-control-hover",
                        "hover:bg-selected-control-hover",
                      ].join(" ")
                    : [
                        "border-border-strong bg-surface",
                        "hover:border-border-hover hover:bg-brand-soft",
                      ].join(" "),
                ].join(" ")}
              />
            </button>
          )}

          {/* Grouping property selector */}
          {groupingProperties.length > 1 && (
            <select
              value={selectedProperty?.property ?? ""}
              onChange={(event) =>
                setSelectedPropertyName(event.target.value)
              }
              className="
                mt-3 w-full rounded-lg border border-border
                bg-surface px-3 py-2
                text-sm text-text outline-none transition-colors
                hover:border-border-strong
                focus:border-focus focus:ring-1 focus:ring-focus
              "
            >
              {groupingProperties.map((groupingProperty) => (
                <option
                  key={groupingProperty.property}
                  value={groupingProperty.property}
                >
                  {groupingProperty.label}
                </option>
              ))}
            </select>
          )}

          {/* Search */}
          {showSearch && (
            <input
              type="search"
              value={searchQuery}
              onChange={(event) => setSearchQuery(event.target.value)}
              placeholder={
                selectedProperty
                  ? "Search groups and features..."
                  : "Search features..."
              }
              className="
                mt-3 w-full rounded-lg border border-border
                bg-surface px-3 py-2
                text-sm text-text outline-none transition-colors
                hover:border-border-strong
                focus:border-focus focus:ring-1 focus:ring-focus
              "
            />
          )}

          {/* Selection */}
          {selectedProperty ? (
            <GroupEditorRows
              rows={rows}
              features={features}
              selectedFeatureIds={selectedFeatureIds}
              searchQuery={searchQuery}
              propertyName={selectedProperty.property}
              isEditing={isEditing}
              onToggleFeature={editor.toggleFeature}
              onAddFeatures={editor.addFeatures}
              onRemoveFeatures={editor.removeFeatures}
            />
          ) : (
            <GroupEditorFeatureList
              featureIds={listedFeatureIds}
              features={features}
              isEditing={isEditing}
              isSearching={searchQuery.trim().length > 0}
              onRemoveFeature={editor.toggleFeature}
            />
          )}

          {/* Bulk selection */}
          {isEditing && (
            <div className="mt-2 flex items-center justify-between">
              <button
                type="button"
                disabled={!canSelectAll}
                onClick={selectAll}
                className={[
                  "rounded text-xs font-medium underline",
                  "transition-colors",
                  "focus-visible:outline-none focus-visible:ring-2",
                  "focus-visible:ring-focus",
                  canSelectAll
                    ? "text-text-secondary hover:text-brand"
                    : "cursor-default text-disabled-text",
                ].join(" ")}
              >
                Select All
              </button>

              <button
                type="button"
                disabled={!canDeselectAll}
                onClick={deselectAll}
                className={[
                  "rounded text-xs font-medium underline",
                  "transition-colors",
                  "focus-visible:outline-none focus-visible:ring-2",
                  "focus-visible:ring-focus",
                  canDeselectAll
                    ? "text-text-secondary hover:text-brand"
                    : "cursor-default text-disabled-text",
                ].join(" ")}
              >
                Deselect All
              </button>
            </div>
          )}

          {/* Workflow buttons */}
          <GroupEditorActions
            isEditing={isEditing}
            isSavedGroup={session.kind === "saved"}
            canApply={editor.canApply}
            canSave={editor.canSave}
            groupName={editor.groupName}
            groupDescription={editor.groupDescription}
            onApply={editor.apply}
            onEdit={onEdit}
            onSave={editor.save}
            onCancel={editor.cancel}
            onDelete={editor.deleteSavedGroup}
            onGroupNameChange={editor.setGroupName}
            onGroupDescriptionChange={editor.setGroupDescription}
          />
        </>
      )}
    </section>
  );
}
