/**
 * Displays quiz groups previously saved by the user.
 *
 * Saved-group rows support:
 *
 * - Activating or deactivating a saved group.
 * - Displaying an optional saved-group description.
 *
 * The active group is edited with the group editor's Edit button below.
 * This component only presents saved-group state and forwards interactions.
 */

"use client";

import type { SavedQuizGroup } from "@/quiz/groupings/feature/types";

/**
 * Props required by the Saved Groups section.
 */
type SavedGroupsSectionProps = {
  /** Groups saved for the current feature quiz. */
  savedGroups: SavedQuizGroup[];

  /** ID of the saved group currently applied to the quiz. */
  activeSavedGroupId: string | null;

  /** ID of the saved group whose description is currently expanded. */
  openDescriptionGroupId: string | null;

  /** Activates or deactivates a saved group. */
  onToggleGroup: (group: SavedQuizGroup) => void;

  /** Opens or closes a saved group's optional description. */
  onToggleDescription: (groupId: string) => void;
};

/**
 * Displays saved feature quiz groups with activation and description
 * controls.
 *
 * The active group uses the primary button blue. Inactive groups are white
 * with a light blue hover.
 *
 * @param props - Saved-group section properties.
 * @param props.savedGroups - Groups persisted for the current quiz.
 * @param props.activeSavedGroupId - ID of the currently active saved group.
 * @param props.openDescriptionGroupId - ID of the group whose description is
 * expanded.
 * @param props.onToggleGroup - Callback for activating or deactivating a group.
 * @param props.onToggleDescription - Callback for toggling a group description.
 * @returns The Saved Groups section.
 */
export default function SavedGroupsSection({
  savedGroups,
  activeSavedGroupId,
  openDescriptionGroupId,
  onToggleGroup,
  onToggleDescription,
}: SavedGroupsSectionProps) {
  /** Whether at least one saved group exists for the current quiz. */
  const hasSavedGroups = savedGroups.length > 0;

  return (
    <section className="border-b border-border py-4">
      {/* Section heading and saved-group count */}
      <div className="mb-2 flex items-center justify-between">
        <h3 className="text-sm font-semibold text-text">
          Saved Groups
        </h3>

        <span className="text-xs text-text-secondary">
          {savedGroups.length}
        </span>
      </div>

      {!hasSavedGroups ? (
        /* Empty saved-groups state */
        <p className="text-xs text-text-secondary">
          Saved groups will appear here.
        </p>
      ) : (
        /* Scrollable saved-group list */
        <div
          className="
            panel-scrollbar max-h-48 space-y-2
            overflow-y-auto overscroll-contain
            rounded-lg border border-border
            bg-surface-muted p-2
          "
        >
          {savedGroups.map((savedGroup) => {
            /** Whether this saved group currently controls the quiz. */
            const isActive = activeSavedGroupId === savedGroup.id;

            /** Whether this group's optional description is expanded. */
            const isDescriptionOpen =
              openDescriptionGroupId === savedGroup.id;

            return (
              <div
                key={savedGroup.id}
                className={[
                  "overflow-hidden rounded-lg border transition-colors",
                  isActive
                    ? [
                        "border-brand bg-button text-button-text",
                        "hover:bg-button-hover",
                      ].join(" ")
                    : [
                        "border-border bg-surface text-text",
                        "hover:bg-selected-surface",
                      ].join(" "),
                ].join(" ")}
              >
                {/* Saved-group primary and secondary controls */}
                <div className="flex items-center">
                  {/* Saved-group activation toggle */}
                  <button
                    type="button"
                    onClick={() => onToggleGroup(savedGroup)}
                    aria-pressed={isActive}
                    className="
                      flex min-w-0 flex-1 items-center
                      px-3 py-2 text-left
                      transition-colors
                      focus-visible:outline-none
                    "
                  >
                    <span className="truncate text-sm font-semibold">
                      {savedGroup.name}
                    </span>
                  </button>

                  {/* Optional description toggle */}
                  {savedGroup.description && (
                    <div className="flex shrink-0 items-center pr-2">
                      <button
                        type="button"
                        onClick={() =>
                          onToggleDescription(savedGroup.id)
                        }
                        title={
                          isDescriptionOpen
                            ? "Hide group description"
                            : "Show group description"
                        }
                        aria-label={
                          isDescriptionOpen
                            ? `Hide description for ${savedGroup.name}`
                            : `Show description for ${savedGroup.name}`
                        }
                        aria-expanded={isDescriptionOpen}
                        className={[
                          "flex h-6 w-6 items-center justify-center rounded-md",
                          "text-xs font-bold transition-colors",
                          "focus-visible:outline-none focus-visible:ring-2",
                          "focus-visible:ring-focus",
                          isActive
                            ? isDescriptionOpen
                              ? "bg-button-text/25 text-button-text"
                              : "text-button-text hover:bg-button-text/20"
                            : isDescriptionOpen
                              ? [
                                  "bg-selected-control text-button-text",
                                  "hover:bg-selected-control-hover",
                                ].join(" ")
                              : [
                                  "text-text-secondary",
                                  "hover:bg-brand-soft hover:text-text",
                                ].join(" "),
                        ].join(" ")}
                      >
                        ?
                      </button>
                    </div>
                  )}
                </div>

                {/* Expanded saved-group description */}
                {savedGroup.description && isDescriptionOpen && (
                  <div
                    className={[
                      "border-t px-3 py-2 text-xs leading-relaxed",
                      isActive
                        ? "border-button-text/30 text-button-text"
                        : "border-border text-text-secondary",
                    ].join(" ")}
                  >
                    {savedGroup.description}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
}
