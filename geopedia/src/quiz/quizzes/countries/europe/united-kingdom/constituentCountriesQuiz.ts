/**
 * Administrative quiz for the constituent countries
 * of the United Kingdom.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { UNITED_KINGDOM_COUNTRY_QUESTIONS } from "./data/admin";

const description =
  `Learn the ${UNITED_KINGDOM_COUNTRY_QUESTIONS.length} constituent countries of the United Kingdom. ` +
  `Wales is displayed with both its English and Welsh names separated by a "/" (English first, Welsh second).`;

export const unitedKingdomConstituentCountriesQuiz: FeatureQuiz = {
  id: "united-kingdom-constituent-countries",
  name: "Constituent Countries",
  description,

  quizTopic: "Administrative Regions",
  kind: "feature",
  mapId: "united-kingdom-constituent-countries",

  answerProperty: "admin_id",
  answerType: "single",

  baseMapLayers: {
    subdivisionLabels: false,
  },

  questions: UNITED_KINGDOM_COUNTRY_QUESTIONS,
};
