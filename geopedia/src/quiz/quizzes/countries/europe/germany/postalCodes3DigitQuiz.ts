import type { FeatureQuiz } from "@/types/quiz";

import { GERMANY_POSTAL_CODE_3_DIGIT_QUESTIONS } from "./data/postalCodes";

const description =
  `Learn the ${GERMANY_POSTAL_CODE_3_DIGIT_QUESTIONS.length} three-digit postal code zones of Germany. ` +
  `Five-digit postal codes are grouped by their first three digits, allowing for more precise geographic identification. ` +
  `For example, the postal code 01067 belongs to the 010-- zone in Dresden. `;

export const germanyPostalCodes3DigitQuiz: FeatureQuiz = {
  id: "germany-postal-codes-3-digit",
  name: "Postleitzahlen - Postal Codes (3 Digits)",
  description,

  quizTopic: "Postal Codes",
  kind: "feature",
  mapId: "germany-postal-codes-3-digit",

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
    ],
  },

  questions: GERMANY_POSTAL_CODE_3_DIGIT_QUESTIONS,
};
