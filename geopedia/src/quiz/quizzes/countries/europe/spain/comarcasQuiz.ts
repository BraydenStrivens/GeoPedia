/**
 * Administrative quiz for Spain's INE comarcas.
 *
 * Supports grouping by autonomous community and province.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { SPAIN_COMARCA_QUESTIONS } from "./data/admin";

const description =
  `Learn the ${SPAIN_COMARCA_QUESTIONS.length} statistical and agricultural comarcas of Spain. ` +
  `Comarcas are geographic subdivisions that generally group neighboring municipalities.`;

export const spainComarcasQuiz: FeatureQuiz = {
  id: "spain-comarcas",
  name: "Comarcas (Counties)",
  description,

  quizTopic: "Administrative Regions",
  kind: "feature",
  mapId: "spain-comarcas",

  answerProperty: "admin_id",
  answerType: "single",

  grouping: {
    properties: [
      {
        property: "autonomous_community",
        label: "Autonomous Community",
        valueType: "string",
      },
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

  questions: SPAIN_COMARCA_QUESTIONS,
};
