/**
 * Administrative quiz for France's communes.
 *
 * Supports hierarchical grouping by region, department,
 * and arrondissement to make studying the large number
 * of communes more manageable.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { FRANCE_COMMUNE_QUESTIONS } from "./data/communes";

const description =
  `Learn the ${FRANCE_COMMUNE_QUESTIONS.length.toLocaleString()} communes of metropolitan France. ` +
  `Communes are the smallest level of local government in France.`;

export const franceCommunesQuiz: FeatureQuiz = {
  id: "france-communes",
  name: "Communes (Municipalities)",
  description,

  quizTopic: "Administrative Regions",
  kind: "feature",
  mapId: "france-communes",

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
      {
        property: "arrondissement",
        label: "Arrondissement",
        valueType: "string",
      },
    ],
  },

  baseMapLayers: {
    subdivisionLabels: false,
  },

  questions: FRANCE_COMMUNE_QUESTIONS,
};
