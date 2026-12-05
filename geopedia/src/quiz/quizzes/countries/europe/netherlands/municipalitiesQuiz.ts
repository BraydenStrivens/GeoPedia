/**
 * Administrative quiz for the Netherlands' municipalities.
 *
 * Supports grouping by province.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { NETHERLANDS_MUNICIPALITY_QUESTIONS } from "./data/admin";

const description =
  `Learn the ${NETHERLANDS_MUNICIPALITY_QUESTIONS.length} municipalities (gemeenten) of the European Netherlands. ` +
  `Municipality names are displayed using their original local names.`;

export const netherlandsMunicipalitiesQuiz: FeatureQuiz = {
  id: "netherlands-municipalities",
  name: "Gemeenten (Municipalities)",
  description,

  quizTopic: "Administrative Regions",
  kind: "feature",
  mapId: "netherlands-municipalities",

  answerProperty: "admin_id",
  answerType: "single",

  grouping: {
    properties: [
      {
        property: "province",
        label: "Province",
        valueType: "string",
      },
    ],
  },

  baseMapLayers: {
    subdivisionLabels: false,
  },

  questions: NETHERLANDS_MUNICIPALITY_QUESTIONS,
};
