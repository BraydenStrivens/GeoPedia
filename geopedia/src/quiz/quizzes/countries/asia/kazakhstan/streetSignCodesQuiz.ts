/**
 * Feature quiz for learning the region letters on Kazakhstan's street signs.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { KAZAKHSTAN_STREET_SIGN_CODE_QUESTIONS } from "./data/streetSignCodes";

const description =
  `Learn the ${KAZAKHSTAN_STREET_SIGN_CODE_QUESTIONS.length} region letters on Kazakhstan's street signs. ` +
  `Newer blue street signs have a QR code at the right end with a short code printed under it, e.g. X1E6B8, ` +
  `and its first letter gives the region. It is rarely readable on Street View, but it pins down the region when it is. `;

export const kazakhstanStreetSignCodesQuiz: FeatureQuiz = {
  id: "kazakhstan-street-sign-codes",
  name: "Street Sign Codes",
  description,

  quizTopic: "Other",
  kind: "feature",
  mapId: "kazakhstan-street-sign-codes",

  answerProperty: "code",
  answerType: "single",

  baseMapLayers: {
    subdivisionLabels: false,
  },

  questions: KAZAKHSTAN_STREET_SIGN_CODE_QUESTIONS,
};
