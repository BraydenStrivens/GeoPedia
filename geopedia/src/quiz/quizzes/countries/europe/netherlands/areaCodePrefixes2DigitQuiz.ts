/**
 * Telephone area code quiz for the Netherlands'
 * two-digit geographic area codes and prefixes.
 *
 * Supports grouping by one-digit prefix.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { NETHERLANDS_AREA_CODE_PREFIX_2_DIGIT_QUESTIONS } from "./data/areaCodes";

const description =
  `Learn the ${NETHERLANDS_AREA_CODE_PREFIX_2_DIGIT_QUESTIONS.length} two-digit geographic telephone area codes and prefixes of the Netherlands. ` +
  `Landline numbers contain 10 digits and begin with 0, which is replaced by +31 in international format. ` +
  `Mobile numbers begin with 06 and are not geographically assigned. ` +
  `A trailing hyphen indicates an incomplete area code.`;

export const netherlandsAreaCodePrefixes2DigitQuiz: FeatureQuiz = {
  id: "netherlands-area-code-prefixes-2-digit",
  name: "2-Digit Area Code Prefixes",
  description,

  quizTopic: "Area Codes",
  kind: "feature",
  mapId: "netherlands-area-code-prefixes-2-digit",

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

  questions: NETHERLANDS_AREA_CODE_PREFIX_2_DIGIT_QUESTIONS,
};
