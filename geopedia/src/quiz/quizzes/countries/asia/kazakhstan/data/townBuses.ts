/**
 * Town bus quiz questions for Kazakhstan.
 *
 * Each question references a canonical town by its GeoNames ID and adds an
 * image prompt, plus an optional label override.
 */

import type { TownQuizQuestionConfig } from "@/types/quiz";

export const KAZAKHSTAN_TOWN_BUS_QUESTIONS: TownQuizQuestionConfig[] =
  [
    {
      townId: "610611",
      prompt: {
        type: "image",
        imageUrl: "/data/countries/kazakhstan/buses/aktobe.webp",
        alt: "City bus in Aktobe",
      },
    },
    {
      townId: "1526384",
      prompt: {
        type: "image",
        imageUrl: "/data/countries/kazakhstan/buses/almaty.webp",
        alt: "City bus in Almaty",
      },
    },
    {
      townId: "1526273",
      prompt: {
        type: "image",
        imageUrl: "/data/countries/kazakhstan/buses/astana.webp",
        alt: "City bus in Astana",
      },
    },
    {
      townId: "609655",
      prompt: {
        type: "image",
        imageUrl: "/data/countries/kazakhstan/buses/karaganda.webp",
        alt: "City bus in Karaganda",
      },
    },
    {
      townId: "1519422",
      prompt: {
        type: "image",
        imageUrl: "/data/countries/kazakhstan/buses/semey.webp",
        alt: "City bus in Semey",
      },
    },
    {
      townId: "1516589",
      label: "Zhezkazgan",
      nativeLabel: "Жезқазған",
      prompt: {
        type: "image",
        imageUrl: "/data/countries/kazakhstan/buses/zhezqazghan.webp",
        alt: "City bus in Zhezkazgan",
      },
    },
  ];
