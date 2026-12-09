/**
 * Geographic telephone area code quiz for the United Kingdom.
 *
 * Supports filtering by city area codes to provide a more
 * manageable subset of geographically useful area codes.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { UNITED_KINGDOM_AREA_CODE_QUESTIONS } from "./data/areaCodes";

const description =
  `Learn the ${UNITED_KINGDOM_AREA_CODE_QUESTIONS.length} geographic telephone area codes included in our United Kingdom dataset. ` +
  `Geographic landline numbers begin with 01 or 02, while mobile numbers generally begin with 07. ` +
  `The country calling code is +44, which replaces the leading 0 in international numbers. ` +
  `Area code boundaries are approximated using OpenStreetMap telephone observations. ` +
  `Use the Cities filter to focus on area codes associated with UK cities.`;

export const unitedKingdomAreaCodesQuiz: FeatureQuiz = {
  id: "united-kingdom-area-codes",
  name: "Area Codes",
  description,

  quizTopic: "Area Codes",
  kind: "feature",
  mapId: "united-kingdom-area-codes",

  answerProperty: "area_code",
  answerType: "single",

  grouping: {
    properties: [
      {
        property: "city",
        label: "Cities Only",
        valueType: "boolean",
      },
    ],
  },

  questions: UNITED_KINGDOM_AREA_CODE_QUESTIONS,
};
