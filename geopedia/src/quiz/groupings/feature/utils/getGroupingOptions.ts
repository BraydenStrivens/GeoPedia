/**
 * Discovers the selectable values available for a configured property-based
 * quiz group.
 *
 * Options are derived directly from the quiz's GeoJSON dataset so the Property
 * Groups UI only displays values that actually occur in the map data.
 *
 * Normalized grouping values are preserved for matching and persistence.
 * Optional `valueLabels` affect presentation only. Boolean grouping options
 * default to the configured property label.
 */

import type { QuizGroupingFeatureCollection } from "@/quiz/groupings/feature/hooks/useQuizGroupingData";
import type { QuizGroupingProperty } from "@/quiz/groupings/feature/types";
import { getFeatureGroupingValues } from "@/quiz/groupings/feature/utils/groupingFeatures";

/**
 * Represents one selectable property value displayed by the Property Groups
 * interface.
 */
export type QuizGroupingOption = {
  /** Normalized grouping value used for matching and saved-group persistence. */
  value: string;

  /** User-facing label displayed beside the property-group checkbox. */
  label: string;
};

/**
 * Discovers every unique value available for one configured grouping property.
 *
 * Each geographic feature may contribute zero, one, or multiple grouping
 * values depending on the property's configured `valueType`.
 *
 * Normalized values remain unchanged for group resolution and persistence.
 * Boolean properties use the configured property label by default, while
 * string-based properties use the normalized value. An optional `valueLabels`
 * mapping can override these display labels.
 *
 * Results are sorted alphabetically by their display labels.
 *
 * @param featureCollection - Complete GeoJSON dataset used by the quiz.
 * @param groupingProperty - Configured GeoJSON property used to create groups.
 * @returns Alphabetically sorted selectable grouping options.
 */
export function getGroupingOptions(
  featureCollection: QuizGroupingFeatureCollection,
  groupingProperty: QuizGroupingProperty,
): QuizGroupingOption[] {
  /** Unique normalized values discovered across the complete GeoJSON dataset. */
  const uniqueValues = new Set<string>();

  for (const feature of featureCollection.features) {
    const featureValues = getFeatureGroupingValues(
      feature,
      groupingProperty,
    );

    for (const value of featureValues) {
      uniqueValues.add(value);
    }
  }

  return Array.from(uniqueValues)
    .map((value) => ({
      value,

      label:
        groupingProperty.valueLabels?.[value] ??
        (groupingProperty.valueType === "boolean"
          ? groupingProperty.label
          : value),
    }))
    .sort((firstOption, secondOption) =>
      firstOption.label.localeCompare(secondOption.label),
    );
}
