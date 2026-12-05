/**
 * Administrative quiz for the Netherlands' provinces.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { NETHERLANDS_PROVINCE_QUESTIONS } from "./data/admin";

const description =
  `Learn the ${NETHERLANDS_PROVINCE_QUESTIONS.length} provinces (provincies) of the Netherlands. ` +
  `Province names are displayed in Dutch, except Fryslân, which uses its official West Frisian name (Friesland in Dutch).`;

export const netherlandsProvincesQuiz: FeatureQuiz = {
  id: "netherlands-provinces",
  name: "Provincies (Provinces)",
  description,

  quizTopic: "Administrative Regions",
  kind: "feature",
  mapId: "netherlands-provinces",

  answerProperty: "admin_id",
  answerType: "single",

  baseMapLayers: {
    subdivisionLabels: false,
  },

  questions: NETHERLANDS_PROVINCE_QUESTIONS,
};
