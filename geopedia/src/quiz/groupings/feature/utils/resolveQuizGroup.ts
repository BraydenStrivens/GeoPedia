/**
 * Resolves an active quiz group into the concrete geographic features and quiz
 * answers belonging to that group.
 *
 * The resolved result is shared by both the map and quiz engine so visible and
 * interactive geography remains synchronized with the questions being asked.
 *
 * Supported group sources:
 *
 * - Full Quiz: every groupable feature in the dataset.
 * - Feature group: features whose stable IDs belong to the group.
 */

import type { MapConfig } from "@/maps/types";
import type { QuizGroupingFeatureCollection } from "@/quiz/groupings/feature/hooks/useQuizGroupingData";
import type {
  ActiveQuizGroup,
  ResolvedQuizGroup,
} from "@/quiz/groupings/feature/types";
import {
  getFeatureQuizAnswers,
  getGroupableFeatureId,
} from "@/quiz/groupings/feature/utils/groupingFeatures";
import type { FeatureQuiz } from "@/types/quiz";

/**
 * Resolves an active quiz group against the quiz's complete GeoJSON dataset.
 *
 * Features without a stable groupable ID are ignored because they cannot be
 * safely synchronized between React grouping state and MapLibre.
 *
 * @param featureCollection - Complete GeoJSON dataset used by the quiz map.
 * @param quiz - Quiz whose answers should be resolved.
 * @param mapConfig - Map configuration providing stable feature identity.
 * @param activeGroup - Group currently applied to the quiz.
 * @returns Feature IDs and quiz answers belonging to the active group.
 */
export function resolveQuizGroup(
  featureCollection: QuizGroupingFeatureCollection,
  quiz: FeatureQuiz,
  mapConfig: MapConfig,
  activeGroup: ActiveQuizGroup,
): ResolvedQuizGroup {
  /** Stable geographic feature IDs belonging to the resolved group. */
  const featureIds = new Set<string>();

  /** Distinct quiz answers represented by the resolved geographic features. */
  const answers = new Set<string>();

  /** Feature IDs of a feature group, or `null` for Full Quiz. */
  const groupFeatureIds =
    activeGroup.type === "features"
      ? new Set(activeGroup.featureIds)
      : null;

  for (const feature of featureCollection.features) {
    const featureId = getGroupableFeatureId(
      feature,
      mapConfig.promoteId,
    );

    if (!featureId) {
      continue;
    }

    if (groupFeatureIds && !groupFeatureIds.has(featureId)) {
      continue;
    }

    featureIds.add(featureId);

    for (const answer of getFeatureQuizAnswers(
      feature,
      quiz.answerProperty,
    )) {
      answers.add(answer);
    }
  }

  return {
    featureIds,
    answers,
  };
}
