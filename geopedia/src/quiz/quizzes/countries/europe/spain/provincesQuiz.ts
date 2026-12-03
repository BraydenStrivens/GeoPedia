/**
 * Administrative quiz for Spain's provinces and autonomous cities.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { SPAIN_PROVINCE_QUESTIONS } from "./data/admin";

const description = `Learn the ${SPAIN_PROVINCE_QUESTIONS.length} provinces and autonomous cities of Spain.`;

export const spainProvincesQuiz: FeatureQuiz = {
  id: "spain-provinces",
  name: "Provincias (Provinces)",
  description,

  quizTopic: "Administrative Regions",
  kind: "feature",
  mapId: "spain-provinces",

  answerProperty: "admin_id",
  answerType: "single",

  grouping: {
    properties: [
      {
        property: "autonomous_community",
        label: "Autonomous Community",
        valueType: "string",
      },
    ],
  },

  baseMapLayers: {
    subdivisionLabels: false,
  },

  questions: SPAIN_PROVINCE_QUESTIONS,
};
