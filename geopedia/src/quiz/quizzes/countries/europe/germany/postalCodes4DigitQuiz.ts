import type { FeatureQuiz } from "@/types/quiz";

import { GERMANY_POSTAL_CODE_4_DIGIT_QUESTIONS } from "./data/postalCodes";

const description =
  `Learn the ${GERMANY_POSTAL_CODE_4_DIGIT_QUESTIONS.length.toLocaleString()} four-digit postal code zones of Germany. ` +
  `Five-digit postal codes are grouped by their first four digits, representing relatively small geographic areas. ` +
  `For example, 01067 belongs to the 0106- zone in Dresden. ` +
  `Postal code boundaries do not necessarily follow administrative boundaries.`;

export const germanyPostalCodes4DigitQuiz: FeatureQuiz = {
  id: "germany-postal-codes-4-digit",
  name: "Postleitzahlen - Postal Codes (4 Digits)",
  description,

  quizTopic: "Postal Codes",
  kind: "feature",
  mapId: "germany-postal-codes-4-digit",

  answerProperty: "code",
  answerType: "single",

  grouping: {
    properties: [
      {
        property: "prefix1",
        label: "1-Digit Prefix",
        valueType: "string",
      },
      {
        property: "prefix2",
        label: "2-Digit Prefix",
        valueType: "string",
      },
      {
        property: "prefix3",
        label: "3-Digit Prefix",
        valueType: "string",
      },
    ],
  },

  questions: GERMANY_POSTAL_CODE_4_DIGIT_QUESTIONS,
};
