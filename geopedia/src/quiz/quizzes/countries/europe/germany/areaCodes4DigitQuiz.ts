import type { FeatureQuiz } from "@/types/quiz";

import { GERMANY_AREA_CODE_4_DIGIT_QUESTIONS } from "./data/areaCodes";

const description =
  `Learn the ${GERMANY_AREA_CODE_4_DIGIT_QUESTIONS.length.toLocaleString()} four-digit telephone area code zones of Germany. ` +
  `Longer area codes are grouped by their first four digits, while shorter complete codes are retained. ` +
  `German landline area codes range from 2 to 5 digits and follow a domestic 0 or international +49. ` +
  `Mobile numbers typically begin with 015, 016, or 017 and do not indicate geographic location.`;

export const germanyAreaCodes4DigitQuiz: FeatureQuiz = {
  id: "germany-area-codes-4-digit",
  name: "Telefonvorwahlen - Area Codes (4 Digits)",
  description,

  quizTopic: "Area Codes",
  kind: "feature",
  mapId: "germany-area-codes-4-digit",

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

  questions: GERMANY_AREA_CODE_4_DIGIT_QUESTIONS,
};
