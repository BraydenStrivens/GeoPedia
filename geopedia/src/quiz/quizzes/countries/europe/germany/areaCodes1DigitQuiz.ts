import type { FeatureQuiz } from "@/types/quiz";

import { GERMANY_AREA_CODE_1_DIGIT_QUESTIONS } from "./data/areaCodes";

const description =
  `Learn the ${GERMANY_AREA_CODE_1_DIGIT_QUESTIONS.length} major telephone area code zones of Germany. ` +
  `Landline area codes begin with digits 2 through 9 after the domestic 0 or international +49. ` +
  `Mobile numbers typically begin with 015, 016, or 017, while special prefixes such as 0800 and 0900 are non-geographic. `;

export const germanyAreaCodes1DigitQuiz: FeatureQuiz = {
  id: "germany-area-codes-1-digit",
  name: "Telefonvorwahlen - Area Codes (1 Digit)",
  description,

  quizTopic: "Area Codes",
  kind: "feature",
  mapId: "germany-area-codes-1-digit",

  answerProperty: "code",
  answerType: "single",

  questions: GERMANY_AREA_CODE_1_DIGIT_QUESTIONS,
};
