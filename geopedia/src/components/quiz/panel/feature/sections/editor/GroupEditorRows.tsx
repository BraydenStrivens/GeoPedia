/**
 * Displays the group editor's selection as rows of one grouping property.
 *
 * Each row is one property value (a region, a prefix, "Cities", ...) with a
 * checkbox for the whole row, its selected/total feature count, and a
 * dropdown listing the row's features with their own checkboxes.
 *
 * The row checkbox has three states derived from the selection:
 *
 * - none: no feature in the row is selected.
 * - partial: some are selected (shown as a dash).
 * - all: every feature in the row is selected.
 *
 * Clicking it selects the whole row, or deselects it when it is already
 * fully selected.
 */

"use client";

import { useMemo, useState } from "react";

import type {
  GroupEditorFeature,
  GroupEditorRow,
} from "@/quiz/groupings/feature/utils/groupEditorItems";

/** Selection state of a row checkbox. */
type RowSelectionState = "none" | "partial" | "all";

/**
 * Props required by the group editor rows.
 */
type GroupEditorRowsProps = {
  /** Rows of the open grouping property. */
  rows: GroupEditorRow[];

  /** Feature items keyed by feature ID, used for labels. */
  features: ReadonlyMap<string, GroupEditorFeature>;

  /** Feature IDs in the group being built. */
  selectedFeatureIds: ReadonlySet<string>;

  /** Search text matched against row labels and feature labels. */
  searchQuery: string;

  /** Open grouping property, so each property remembers its open rows. */
  propertyName: string;

  /** Whether checkboxes can change the selection. */
  isEditing: boolean;

  /** Adds or removes one feature. */
  onToggleFeature: (featureId: string) => void;

  /** Adds features to the selection. */
  onAddFeatures: (featureIds: Iterable<string>) => void;

  /** Removes features from the selection. */
  onRemoveFeatures: (featureIds: Iterable<string>) => void;
};

/**
 * Props required by the three-state row checkbox.
 */
type RowCheckboxProps = {
  /** Selection state shown by the checkbox. */
  state: RowSelectionState;

  /** Whether the checkbox is read-only. */
  disabled: boolean;

  /** Accessible label describing the row. */
  label: string;

  /** Called when the checkbox is clicked. */
  onChange: () => void;
};

/**
 * Checkbox showing none, partial (dash), or all.
 *
 * Browsers only expose the dash through the `indeterminate` DOM property, so
 * it is set from a ref on every render.
 *
 * @param props - Checkbox state and callback.
 * @returns The row checkbox.
 */
function RowCheckbox({
  state,
  disabled,
  label,
  onChange,
}: RowCheckboxProps) {
  return (
    <input
      type="checkbox"
      ref={(element) => {
        if (element) {
          element.indeterminate = state === "partial";
        }
      }}
      checked={state === "all"}
      disabled={disabled}
      onChange={onChange}
      aria-label={label}
      className={[
        "h-4 w-4 shrink-0 accent-[var(--brand-color)]",
        disabled ? "cursor-default" : "cursor-pointer",
      ].join(" ")}
    />
  );
}

/**
 * Displays the property rows with lazily rendered feature dropdowns.
 *
 * While searching, a row whose label matches shows all of its features. A row
 * that only matches through some features shows just those features, opened.
 * Counts and row checkboxes always describe the whole row.
 *
 * @param props - Rows, selection, and selection callbacks.
 * @returns The scrollable row list.
 */
export default function GroupEditorRows({
  rows,
  features,
  selectedFeatureIds,
  searchQuery,
  propertyName,
  isEditing,
  onToggleFeature,
  onAddFeatures,
  onRemoveFeatures,
}: GroupEditorRowsProps) {
  /** Open rows, keyed by property and value. */
  const [expandedRowKeys, setExpandedRowKeys] = useState<Set<string>>(
    () => new Set(),
  );

  /** Rows matching the search, with the features each one should list. */
  const visibleRows = useMemo(() => {
    const query = searchQuery.trim().toLocaleLowerCase();

    if (!query) {
      return rows.map((row) => ({
        row,
        listedFeatureIds: row.featureIds,
        isSearchExpanded: false,
      }));
    }

    return rows.flatMap((row) => {
      if (row.label.toLocaleLowerCase().includes(query)) {
        return [
          {
            row,
            listedFeatureIds: row.featureIds,
            isSearchExpanded: false,
          },
        ];
      }

      const matchingFeatureIds = row.featureIds.filter((featureId) =>
        (features.get(featureId)?.label ?? "")
          .toLocaleLowerCase()
          .includes(query),
      );

      return matchingFeatureIds.length > 0
        ? [
            {
              row,
              listedFeatureIds: matchingFeatureIds,
              isSearchExpanded: true,
            },
          ]
        : [];
    });
  }, [rows, features, searchQuery]);

  /**
   * Opens or closes one row's dropdown.
   *
   * @param rowKey - Key of the row.
   */
  function toggleRowExpanded(rowKey: string): void {
    setExpandedRowKeys((previous) => {
      const next = new Set(previous);

      if (next.has(rowKey)) {
        next.delete(rowKey);
      } else {
        next.add(rowKey);
      }

      return next;
    });
  }

  return (
    <div
      className="
        panel-scrollbar mt-2 max-h-80
        overflow-y-auto overscroll-contain
        rounded-lg border border-border
        bg-surface-muted p-2
      "
    >
      {visibleRows.length === 0 ? (
        /* No matching rows */
        <p className="px-2 py-3 text-center text-xs text-text-secondary">
          No matching groups
        </p>
      ) : (
        <ul className="space-y-1">
          {visibleRows.map(
            ({ row, listedFeatureIds, isSearchExpanded }) => {
              const rowKey = `${propertyName}\u0000${row.value}`;

              const selectedCount = row.featureIds.reduce(
                (count, featureId) =>
                  selectedFeatureIds.has(featureId)
                    ? count + 1
                    : count,
                0,
              );

              const state: RowSelectionState =
                selectedCount === 0
                  ? "none"
                  : selectedCount === row.featureIds.length
                    ? "all"
                    : "partial";

              const isExpanded =
                isSearchExpanded || expandedRowKeys.has(rowKey);

              return (
                <li key={rowKey}>
                  {/* Row header */}
                  <div className="flex items-center gap-2 rounded-md px-1 py-0.5">
                    {/* Whole-row checkbox */}
                    <RowCheckbox
                      state={state}
                      disabled={!isEditing}
                      label={`Select ${row.label}`}
                      onChange={() =>
                        state === "all"
                          ? onRemoveFeatures(row.featureIds)
                          : onAddFeatures(row.featureIds)
                      }
                    />

                    {/* Row label, also toggles the dropdown */}
                    <button
                      type="button"
                      onClick={() => toggleRowExpanded(rowKey)}
                      className={[
                        "min-w-0 flex-1 truncate text-left text-sm",
                        "transition-colors hover:text-brand",
                        "focus-visible:outline-none focus-visible:ring-2",
                        "focus-visible:ring-focus",
                        state === "none" ? "text-text" : "text-brand",
                      ].join(" ")}
                    >
                      {row.label}
                    </button>

                    {/* Selected / total */}
                    <span className="shrink-0 text-xs tabular-nums text-text-secondary">
                      {selectedCount}/{row.featureIds.length}
                    </span>

                    {/* Dropdown chevron */}
                    <button
                      type="button"
                      onClick={() => toggleRowExpanded(rowKey)}
                      aria-expanded={isExpanded}
                      aria-label={
                        isExpanded
                          ? `Hide ${row.label} features`
                          : `Show ${row.label} features`
                      }
                      className="
                      flex h-5 w-5 shrink-0 items-center justify-center
                      rounded text-text-secondary transition-colors
                      hover:bg-brand-soft hover:text-text
                      focus-visible:outline-none focus-visible:ring-2
                      focus-visible:ring-focus
                    "
                    >
                      <svg
                        viewBox="0 0 24 24"
                        fill="none"
                        stroke="currentColor"
                        strokeWidth="2"
                        className={[
                          "h-4 w-4 transition-transform duration-200",
                          isExpanded ? "rotate-180" : "",
                        ].join(" ")}
                        aria-hidden="true"
                      >
                        <path
                          strokeLinecap="round"
                          strokeLinejoin="round"
                          d="m6 9 6 6 6-6"
                        />
                      </svg>
                    </button>
                  </div>

                  {/* Row features, rendered only while open */}
                  {isExpanded && (
                    <ul className="mb-1 ml-3 mt-0.5 space-y-0.5 border-l border-border pl-3">
                      {listedFeatureIds.map((featureId) => {
                        const isSelected =
                          selectedFeatureIds.has(featureId);

                        return (
                          <li key={featureId}>
                            <label
                              className={[
                                "flex items-center gap-2 text-sm",
                                "transition-colors",
                                isEditing
                                  ? "cursor-pointer hover:text-brand"
                                  : "cursor-default",
                                isSelected
                                  ? "text-brand"
                                  : "text-text",
                              ].join(" ")}
                            >
                              <input
                                type="checkbox"
                                checked={isSelected}
                                disabled={!isEditing}
                                onChange={() =>
                                  onToggleFeature(featureId)
                                }
                                className={[
                                  "h-4 w-4 shrink-0",
                                  "accent-[var(--brand-color)]",
                                  isEditing
                                    ? "cursor-pointer"
                                    : "cursor-default",
                                ].join(" ")}
                              />

                              <span className="min-w-0 truncate">
                                {features.get(featureId)?.label ??
                                  featureId}
                              </span>
                            </label>
                          </li>
                        );
                      })}
                    </ul>
                  )}
                </li>
              );
            },
          )}
        </ul>
      )}
    </div>
  );
}
