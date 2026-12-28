/**
 * Builds the display data used by the feature quiz group editor.
 *
 * The editor works on one selection: a set of stable feature IDs. Everything
 * it displays is derived from that set and the quiz's GeoJSON:
 *
 * - One item per geographic feature, with its human-readable label.
 * - For the open grouping property, one row per property value listing the
 *   features in that value. Features without a value (for example non-cities
 *   under a boolean "Cities" property) are collected in an "Other" row.
 *
 * Rows are only a way of organising features. They are never stored, so
 * deselecting one feature of a row simply makes that row partly selected.
 */

import type { QuizGroupingFeatureCollection } from "@/quiz/groupings/feature/hooks/useQuizGroupingData";
import type { QuizGroupingProperty } from "@/quiz/groupings/feature/types";
import { getGroupingOptions } from "@/quiz/groupings/feature/utils/getGroupingOptions";
import {
  getFeatureGroupingValues,
  getFeatureQuizAnswers,
  getGroupableFeatureId,
} from "@/quiz/groupings/feature/utils/groupingFeatures";
import type { FeatureQuiz } from "@/types/quiz";

/** Row value used for features without a value for the open property. */
export const OTHER_ROW_VALUE = "__other__";

/**
 * Display information for one geographic feature.
 */
export type GroupEditorFeature = {
  /** Stable geographic feature ID stored by groups. */
  featureId: string;

  /** Raw quiz answers represented by this feature. */
  answers: string[];

  /**
   * Human-readable label: the feature's display answers joined with commas,
   * or "Unknown Answer" when the feature has none.
   */
  label: string;
};

/**
 * One property-value row of the group editor.
 */
export type GroupEditorRow = {
  /** Raw property value, or `OTHER_ROW_VALUE` for the Other row. */
  value: string;

  /** User-facing row label. */
  label: string;

  /** IDs of the features in this row, sorted by feature label. */
  featureIds: string[];
};

/**
 * Builds a display item for every groupable feature in the quiz.
 *
 * Display labels come from the quiz questions so they match what the quiz
 * shows. Questions without an explicit display label use their answer.
 *
 * @param featureCollection - Complete GeoJSON dataset used by the quiz.
 * @param promoteId - Optional GeoJSON property promoted to feature IDs.
 * @param quiz - Quiz providing answer properties and display labels.
 * @returns Feature items keyed by feature ID, in GeoJSON order.
 */
export function getGroupEditorFeatures(
  featureCollection: QuizGroupingFeatureCollection,
  promoteId: string | undefined,
  quiz: FeatureQuiz,
): Map<string, GroupEditorFeature> {
  const displayByAnswer = new Map(
    quiz.questions.map((question) => [
      question.answer,
      question.display ?? question.answer,
    ]),
  );

  const features = new Map<string, GroupEditorFeature>();

  for (const feature of featureCollection.features) {
    const featureId = getGroupableFeatureId(feature, promoteId);

    if (!featureId) {
      continue;
    }

    const answers = getFeatureQuizAnswers(
      feature,
      quiz.answerProperty,
    );

    const displayAnswers = [
      ...new Set(
        answers.map(
          (answer) => displayByAnswer.get(answer) ?? answer,
        ),
      ),
    ];

    features.set(featureId, {
      featureId,
      answers,
      label:
        displayAnswers.length > 0
          ? displayAnswers.join(", ")
          : "Unknown Answer",
    });
  }

  return features;
}

/**
 * Compares two features by label for sorted lists.
 *
 * @param features - Feature items keyed by ID.
 * @returns Comparator ordering feature IDs by their labels.
 */
export function compareFeatureLabels(
  features: ReadonlyMap<string, GroupEditorFeature>,
): (firstId: string, secondId: string) => number {
  return (firstId, secondId) =>
    (features.get(firstId)?.label ?? firstId).localeCompare(
      features.get(secondId)?.label ?? secondId,
    );
}

/**
 * Builds the group editor rows for one grouping property.
 *
 * Only features in `availableFeatureIds` are included, so filters such as
 * GeoGuessr Only hide features from the rows. A feature with several values
 * (string-array properties) appears in each of its rows. Features without a
 * value are collected in a trailing "Other" row, which is omitted when empty.
 *
 * @param featureCollection - Complete GeoJSON dataset used by the quiz.
 * @param promoteId - Optional GeoJSON property promoted to feature IDs.
 * @param groupingProperty - Property whose values become rows.
 * @param features - Feature items keyed by ID, used for sorting.
 * @param availableFeatureIds - Features that may appear in the rows.
 * @returns Rows sorted by label, followed by the Other row when needed.
 */
export function getGroupEditorRows(
  featureCollection: QuizGroupingFeatureCollection,
  promoteId: string | undefined,
  groupingProperty: QuizGroupingProperty,
  features: ReadonlyMap<string, GroupEditorFeature>,
  availableFeatureIds: ReadonlySet<string>,
): GroupEditorRow[] {
  const featureIdsByValue = new Map<string, string[]>();
  const otherFeatureIds: string[] = [];

  for (const feature of featureCollection.features) {
    const featureId = getGroupableFeatureId(feature, promoteId);

    if (!featureId || !availableFeatureIds.has(featureId)) {
      continue;
    }

    const values = getFeatureGroupingValues(
      feature,
      groupingProperty,
    );

    if (values.length === 0) {
      otherFeatureIds.push(featureId);
      continue;
    }

    for (const value of new Set(values)) {
      const featureIds = featureIdsByValue.get(value) ?? [];

      featureIds.push(featureId);
      featureIdsByValue.set(value, featureIds);
    }
  }

  const byLabel = compareFeatureLabels(features);

  const rows: GroupEditorRow[] = getGroupingOptions(
    featureCollection,
    groupingProperty,
  )
    .filter((option) => featureIdsByValue.has(option.value))
    .map((option) => ({
      value: option.value,
      label: option.label,
      featureIds: (featureIdsByValue.get(option.value) ?? []).sort(
        byLabel,
      ),
    }));

  if (otherFeatureIds.length > 0) {
    rows.push({
      value: OTHER_ROW_VALUE,
      label: "Other",
      featureIds: otherFeatureIds.sort(byLabel),
    });
  }

  return rows;
}
