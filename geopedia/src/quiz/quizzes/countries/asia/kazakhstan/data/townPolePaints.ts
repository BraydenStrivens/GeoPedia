/**
 * Town pole paint quiz questions for Kazakhstan.
 *
 * Each question references a canonical town by its GeoNames ID and adds an
 * image prompt, plus an optional label override.
 */

import type { TownQuizQuestionConfig } from "@/types/quiz";

export const KAZAKHSTAN_TOWN_POLE_PAINT_QUESTIONS: TownQuizQuestionConfig[] =
  [
    {
      townId: "1522203",
      prompt: {
        type: "image",
        imageUrl:
          "/data/countries/kazakhstan/pole-paints/kokshetau.webp",
        alt: "Pole paint in Kokshetau",
      },
    },
    {
      townId: "1519928",
      prompt: {
        type: "image",
        imageUrl:
          "/data/countries/kazakhstan/pole-paints/kostanay.webp",
        alt: "Pole paint in Kostanay",
      },
    },
    {
      townId: "1519922",
      prompt: {
        type: "image",
        imageUrl:
          "/data/countries/kazakhstan/pole-paints/kyzylorda_poles.webp",
        alt: "Pole paint in Kyzylorda",
      },
    },
    {
      townId: "1519922",
      prompt: {
        type: "image",
        imageUrl:
          "/data/countries/kazakhstan/pole-paints/kyzylorda_lamp_posts.webp",
        alt: "Lamp post paint in Kyzylorda",
      },
    },
    {
      townId: "1520172",
      prompt: {
        type: "image",
        imageUrl:
          "/data/countries/kazakhstan/pole-paints/petropavl.webp",
        alt: "Pole paint in Petropavl",
      },
    },
    {
      townId: "1519843",
      prompt: {
        type: "image",
        imageUrl: "/data/countries/kazakhstan/pole-paints/rudny.webp",
        alt: "Pole paint in Rudny",
      },
    },
    {
      townId: "1519244",
      prompt: {
        type: "image",
        imageUrl:
          "/data/countries/kazakhstan/pole-paints/shchuchinsk.webp",
        alt: "Pole paint in Shchuchinsk",
      },
    },
    {
      townId: "1524325",
      prompt: {
        type: "image",
        imageUrl:
          "/data/countries/kazakhstan/pole-paints/ekibastuz.webp",
        alt: "Pole paint in Ekibastuz",
      },
    },
    {
      townId: "1522751",
      prompt: {
        type: "image",
        imageUrl:
          "/data/countries/kazakhstan/pole-paints/kentau.webp",
        alt: "Pole paint in Kentau",
      },
    },
    {
      townId: "1516905",
      prompt: {
        type: "image",
        imageUrl: "/data/countries/kazakhstan/pole-paints/taraz.webp",
        alt: "Pole paint in Taraz",
      },
    },
    {
      townId: "1537939",
      label: "Akmola Region",
      nativeLabel: "Ақмола облысы",
      prompt: {
        type: "image",
        imageUrl:
          "/data/countries/kazakhstan/pole-paints/akmola_region.webp",
        alt: "Pole paint in Akmola Region",
      },
    },
    {
      townId: "610529",
      label: "Atyrau Region",
      nativeLabel: "Атырау облысы",
      prompt: {
        type: "image",
        imageUrl:
          "/data/countries/kazakhstan/pole-paints/atyrau_region.webp",
        alt: "Pole paint in Atyrau Region",
      },
    },
    {
      townId: "608668",
      label: "West Kazakhstan Region",
      nativeLabel: "Батыс Қазақстан облысы",
      prompt: {
        type: "image",
        imageUrl:
          "/data/countries/kazakhstan/pole-paints/west_kazakhstan_region.webp",
        alt: "Pole paint in West Kazakhstan Region",
      },
    },
  ];
