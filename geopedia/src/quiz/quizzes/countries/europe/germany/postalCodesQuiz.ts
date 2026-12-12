import type { FeatureQuiz } from "@/types/quiz";

import { GERMANY_POSTAL_CODE_QUESTIONS } from "./data/postalCodes";

const description =
  `Learn the ${GERMANY_POSTAL_CODE_QUESTIONS.length.toLocaleString()} geographic postal code areas included in Germany's postal code dataset. ` +
  `German postal codes (Postleitzahlen or PLZ) consist of exactly five digits, including any leading zeros. ` +
  `For example, 01067 corresponds to part of Dresden, while 10115 corresponds to part of Berlin. ` +
  `The dataset also includes four predominantly Austrian postal code areas grouped under Bayern.`;

export const germanyPostalCodesQuiz: FeatureQuiz = {
  id: "germany-postal-codes",
  name: "Postleitzahlen - Postal Codes (Full)",
  description,

  quizTopic: "Postal Codes",
  kind: "feature",
  mapId: "germany-postal-codes",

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
      {
        property: "prefix4",
        label: "4-Digit Prefix",
        valueType: "string",
      },
    ],
  },

  questions: GERMANY_POSTAL_CODE_QUESTIONS,
};
