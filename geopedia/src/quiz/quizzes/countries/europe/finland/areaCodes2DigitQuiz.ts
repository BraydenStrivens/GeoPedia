/**
 * Feature quiz for learning Finland's 2-digit telephone area code zones.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { FINLAND_AREA_CODE_2_DIGIT_QUESTIONS } from "./data/areaCodes";

const description =
  `Learn Finland's ${FINLAND_AREA_CODE_2_DIGIT_QUESTIONS.length} telephone area code zones by their first two digits, including the leading 0. ` +
  `02, 03, 05, 06, 08 and 09 are complete area codes, while 01 covers the seven 3-digit codes 013 to 019, spread from Åland to North Karelia and Lapland. ` +
  `Numbers beginning with 04 or 050 are mobile and do not indicate a location. ` +
  `The zones are approximated from OpenStreetMap telephone numbers.`;

export const finlandAreaCodes2DigitQuiz: FeatureQuiz = {
  id: "finland-area-codes-2-digit",
  name: "Suuntanumerot - Area Codes (2 Digits)",
  description,

  quizTopic: "Area Codes",
  kind: "feature",
  mapId: "finland-area-codes-2-digit",

  answerProperty: "code",
  answerType: "single",

  questions: FINLAND_AREA_CODE_2_DIGIT_QUESTIONS,
};
