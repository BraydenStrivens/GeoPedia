/**
 * Quiz for Spain's provincial road prefixes.
 *
 * Supports multiple road prefixes per province or island group,
 * including prefixes shared by multiple geographic features.
 *
 * Supports hierarchical grouping by autonomous community
 * and province.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { SPAIN_PROVINCIAL_ROAD_PREFIX_QUESTIONS } from "./data/roadPrefixes";

const description =
  `Learn the ${SPAIN_PROVINCIAL_ROAD_PREFIX_QUESTIONS.length} road prefixes associated with Spain's provinces and islands. ` +
  `Some prefixes are shared by multiple provinces, while individual islands may have their own prefixes.`;

export const spainProvincialRoadPrefixesQuiz: FeatureQuiz = {
  id: "spain-provincial-road-prefixes",
  name: "Provincial Road Prefixes",
  description,

  quizTopic: "Other",
  kind: "feature",
  mapId: "spain-provincial-road-prefixes",

  answerProperty: "road_prefixes",
  answerType: "multiple",

  grouping: {
    properties: [
      {
        property: "autonomous_community",
        label: "Autonomous Community",
        valueType: "string",
      },
    ],
  },

  questions: SPAIN_PROVINCIAL_ROAD_PREFIX_QUESTIONS,
};
