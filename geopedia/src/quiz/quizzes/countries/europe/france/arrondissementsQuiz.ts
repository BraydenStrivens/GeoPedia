/**
 * Administrative quiz for France's arrondissements.
 *
 * Supports hierarchical grouping by region and department.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { FRANCE_ARRONDISSEMENT_QUESTIONS } from "./data/admin";

const description =
  `Learn the ${FRANCE_ARRONDISSEMENT_QUESTIONS.length} arrondissements of metropolitan France. ` +
  `Arrondissements are administrative subdivisions of departments.`;

export const franceArrondissementsQuiz: FeatureQuiz = {
  id: "france-arrondissements",
  name: "Arrondissements (Districts)",
  description,

  quizTopic: "Administrative Regions",
  kind: "feature",
  mapId: "france-arrondissements",

  answerProperty: "admin_id",
  answerType: "single",

  grouping: {
    properties: [
      {
        property: "region",
        label: "Region",
        valueType: "string",
      },
      {
        property: "department",
        label: "Department",
        valueType: "string",
      },
    ],
  },

  baseMapLayers: {
    subdivisionLabels: false,
  },

  questions: FRANCE_ARRONDISSEMENT_QUESTIONS,
};
