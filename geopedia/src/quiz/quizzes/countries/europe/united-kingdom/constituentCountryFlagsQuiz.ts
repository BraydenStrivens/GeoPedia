/**
 * Flag recognition quiz for the constituent countries
 * of the United Kingdom.
 *
 * Reuses the existing constituent countries map configuration.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { UNITED_KINGDOM_COUNTRY_FLAG_QUESTIONS } from "./data/flags";

const description =
  `Learn to recognize the flags associated with the ${UNITED_KINGDOM_COUNTRY_FLAG_QUESTIONS.length} constituent countries of the United Kingdom. ` +
  `Northern Ireland is represented by the Ulster Banner, which is commonly associated with Northern Ireland but is no longer an official flag. ` +
  `Wales is displayed with both its English and Welsh names separated by a "/" (English first, Welsh second).`;

export const unitedKingdomConstituentCountryFlagsQuiz: FeatureQuiz = {
  id: "united-kingdom-constituent-country-flags",
  name: "Constituent Country Flags",
  description,

  quizTopic: "Administrative Regions",
  kind: "feature",
  mapId: "united-kingdom-constituent-countries",

  answerProperty: "admin_id",
  answerType: "single",

  baseMapLayers: {
    subdivisionLabels: false,
  },

  questions: UNITED_KINGDOM_COUNTRY_FLAG_QUESTIONS,
};
