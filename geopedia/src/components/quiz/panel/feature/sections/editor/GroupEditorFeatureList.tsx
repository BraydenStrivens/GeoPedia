/**
 * Displays the group editor's selection as a flat list of features.
 *
 * Used by quizzes without grouping properties, where there are no rows to
 * organise features by. Features are added by clicking them on the map and
 * removed with their × button.
 */

"use client";

import type { GroupEditorFeature } from "@/quiz/groupings/feature/utils/groupEditorItems";

/**
 * Props required by the flat feature list.
 */
type GroupEditorFeatureListProps = {
  /** Selected feature IDs to list, already sorted and searched. */
  featureIds: string[];

  /** Feature items keyed by feature ID, used for labels. */
  features: ReadonlyMap<string, GroupEditorFeature>;

  /** Whether features can be removed. */
  isEditing: boolean;

  /** Whether a search is filtering the list. */
  isSearching: boolean;

  /** Removes one feature from the selection. */
  onRemoveFeature: (featureId: string) => void;
};

/**
 * Displays the selected features with remove buttons while editing.
 *
 * @param props - Listed features and the remove callback.
 * @returns The scrollable feature list.
 */
export default function GroupEditorFeatureList({
  featureIds,
  features,
  isEditing,
  isSearching,
  onRemoveFeature,
}: GroupEditorFeatureListProps) {
  return (
    <div
      className="
        panel-scrollbar mt-2 max-h-64 space-y-1
        overflow-y-auto overscroll-contain
        rounded-lg border border-border
        bg-surface-muted p-2
      "
    >
      {featureIds.length === 0 ? (
        /* Empty list */
        <p className="px-1 py-2 text-center text-xs text-text-secondary">
          {isSearching
            ? "No matching features"
            : "Select features on the map."}
        </p>
      ) : (
        featureIds.map((featureId) => (
          <div
            key={featureId}
            className="
              flex items-center justify-between gap-2
              rounded-md px-2 py-1
              text-sm text-text
            "
          >
            {/* Feature label */}
            <span className="min-w-0 flex-1 truncate">
              {features.get(featureId)?.label ?? featureId}
            </span>

            {/* Remove feature */}
            {isEditing && (
              <button
                type="button"
                onClick={() => onRemoveFeature(featureId)}
                title="Remove feature"
                aria-label="Remove selected feature"
                className="
                  flex h-5 w-5 shrink-0 items-center justify-center
                  rounded text-sm font-bold text-text-secondary
                  transition-colors
                  hover:bg-brand-soft hover:text-brand
                  focus-visible:outline-none focus-visible:ring-2
                  focus-visible:ring-focus
                "
              >
                ×
              </button>
            )}
          </div>
        ))
      )}
    </div>
  );
}
