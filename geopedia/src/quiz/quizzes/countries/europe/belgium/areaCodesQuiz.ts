/**
 * Telephone area code quiz for Belgium's full
 * geographic area codes.
 *
 * Supports grouping by one-digit area code prefix.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { BELGIUM_AREA_CODE_QUESTIONS } from "./data/areaCodes";

const description =
  `Learn the ${BELGIUM_AREA_CODE_QUESTIONS.length} geographic telephone area codes of Belgium. ` +
  `Landline numbers contain 9 digits, with a one- or two-digit area code following the leading 0. ` +
  `The four single-digit area codes are 02 (Brussels), 03 (Antwerp), 04 (Liège), and 09 (Ghent). ` +
  `Mobile numbers contain 10 digits, begin with 045-049, and are not geographically assigned.`;

export const belgiumAreaCodesQuiz: FeatureQuiz = {
  id: "belgium-area-codes",
  name: "2-Digit Area Codes",
  description,

  quizTopic: "Area Codes",
  kind: "feature",
  mapId: "belgium-area-codes",

  answerProperty: "area_code",
  answerType: "single",

  grouping: {
    properties: [
      {
        property: "prefix",
        label: "1-Digit Prefix",
        valueType: "string",
      },
    ],
  },

  questions: BELGIUM_AREA_CODE_QUESTIONS,
};
