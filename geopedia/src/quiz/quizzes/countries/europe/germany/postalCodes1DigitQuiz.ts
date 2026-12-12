import type { FeatureQuiz } from "@/types/quiz";

import { GERMANY_POSTAL_CODE_1_DIGIT_QUESTIONS } from "./data/postalCodes";

const description =
  `Learn the ${GERMANY_POSTAL_CODE_1_DIGIT_QUESTIONS.length} one-digit postal code zones of Germany. ` +
  `German postal codes (Postleitzahlen or PLZ) consist of five digits and may begin with zero. ` +
  `The first digit identifies a broad geographic zone, making it particularly useful for narrowing down locations in GeoGuessr.`;

export const germanyPostalCodes1DigitQuiz: FeatureQuiz = {
  id: "germany-postal-codes-1-digit",
  name: "Postleitzahlen - Postal Codes (1 Digit)",
  description,

  quizTopic: "Postal Codes",
  kind: "feature",
  mapId: "germany-postal-codes-1-digit",

  answerProperty: "code",
  answerType: "single",

  questions: GERMANY_POSTAL_CODE_1_DIGIT_QUESTIONS,
};
