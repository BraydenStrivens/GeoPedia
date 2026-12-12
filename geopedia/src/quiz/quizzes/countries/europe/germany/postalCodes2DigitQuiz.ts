import type { FeatureQuiz } from "@/types/quiz";

import { GERMANY_POSTAL_CODE_2_DIGIT_QUESTIONS } from "./data/postalCodes";

const description =
  `Learn the ${GERMANY_POSTAL_CODE_2_DIGIT_QUESTIONS.length} two-digit postal code zones of Germany. ` +
  `German postal codes consist of five digits, with the first two digits identifying a more specific geographic area. ` +
  `For example, 10--- corresponds to part of Berlin, 20--- to part of Hamburg, and 80--- to part of Munich. ` +
  `Postal codes are commonly displayed alongside town names on business signs and addresses.`;

export const germanyPostalCodes2DigitQuiz: FeatureQuiz = {
  id: "germany-postal-codes-2-digit",
  name: "Postleitzahlen - Postal Codes (2 Digits)",
  description,

  quizTopic: "Postal Codes",
  kind: "feature",
  mapId: "germany-postal-codes-2-digit",

  answerProperty: "code",
  answerType: "single",

  grouping: {
    properties: [
      {
        property: "prefix1",
        label: "1-Digit Prefix",
        valueType: "string",
      },
    ],
  },

  questions: GERMANY_POSTAL_CODE_2_DIGIT_QUESTIONS,
};
