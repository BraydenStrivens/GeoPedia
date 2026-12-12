import type { FeatureQuiz } from "@/types/quiz";

import { GERMANY_AREA_CODE_QUESTIONS } from "./data/areaCodes";

const description =
  `Learn all ${GERMANY_AREA_CODE_QUESTIONS.length.toLocaleString()} geographic telephone area codes of Germany. ` +
  `Landline area codes range from 2 to 5 digits, excluding the domestic leading 0 (e.g. 030 1234567 or +49 30 1234567). ` +
  `Mobile numbers typically begin with 015, 016, or 017 and are not geographically assigned. `;

export const germanyAreaCodesQuiz: FeatureQuiz = {
  id: "germany-area-codes",
  name: "Telefonvorwahlen - Area Codes (Full)",
  description,

  quizTopic: "Area Codes",
  kind: "feature",
  mapId: "germany-area-codes",

  answerProperty: "code",
  answerType: "single",

  grouping: {
    properties: [
      {
        property: "state",
        label: "Federal State",
        valueType: "string",
      },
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

  questions: GERMANY_AREA_CODE_QUESTIONS,
};
