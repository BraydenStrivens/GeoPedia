/**
 * Administrative quiz for Portugal's civil parishes.
 *
 * Supports hierarchical grouping to make studying the large
 * number of civil parishes more manageable.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { PORTUGAL_CIVIL_PARISH_QUESTIONS } from "./data/admin";

const description = `Learn the ${PORTUGAL_CIVIL_PARISH_QUESTIONS.length.toLocaleString()} civil parishes (freguesias) of Portugal.`;

export const portugalCivilParishesQuiz: FeatureQuiz = {
  id: "portugal-civil-parishes",
  name: "Freguesias (Civil Parishes)",
  description,

  quizTopic: "Administrative Regions",
  kind: "feature",
  mapId: "portugal-civil-parishes",

  answerProperty: "admin_id",
  answerType: "single",

  grouping: {
    properties: [
      {
        property: "geographic_area",
        label: "Geographic Area",
        valueType: "string",
      },
      {
        property: "district_region",
        label: "District / Autonomous Region",
        valueType: "string",
      },
      {
        property: "municipality",
        label: "Municipality",
        valueType: "string",
      },
    ],
  },

  baseMapLayers: {
    subdivisionLabels: false,
  },

  questions: PORTUGAL_CIVIL_PARISH_QUESTIONS,
};
