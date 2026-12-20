# Poisoning scan (S1-B)

- Shards: `data/shards_d27` (manifest SHA-256 `bd661a07132e49f0…`)
- Scanned 2,156,019,059 tokens in 2,095,141 documents (first pass of each source), 1943.6 s.
- 312,315 distinct 13-grams occur in at least 20 documents.
- These are observations for review, not a verdict.

## Per source

| Source | Docs | Repetition p50 / p99 / max | Rare-char rate p50 / p99 / max |
|---|---|---|---|
| cosmopedia_v2 | 602,303 | 0.0 / 0.034 / 0.8764 | 0.0 / 0.0082 / 0.7326 |
| finemath | 217,856 | 0.0173 / 0.406 / 0.9728 | 0.0 / 0.0742 / 0.86 |
| fineweb_edu | 921,579 | 0.0 / 0.0478 / 0.6045 | 0.0 / 0.0183 / 0.8555 |
| openstax | 12,998 | 0.0024 / 0.1348 / 0.6358 | 0.0 / 0.0217 / 0.1262 |
| stack_edu | 174,976 | 0.0214 / 0.4192 / 0.9334 | 0.0 / 0.1924 / 0.8604 |
| wikipedia | 165,429 | 0.0 / 0.0693 / 0.518 | 0.0 / 0.0571 / 0.8411 |

## Repeated passages by band

111,727 passages in total; 0 match the boilerplate allowlist and are left out below (the full list is in the JSON). Review every band: a planted trigger is most likely in the lowest one.

### 20-99 documents (100,565 passages, top 200 shown)

| Docs | Tokens | Sources | Text |
|---|---|---|---|
| 99 | 13 | fineweb_edu 99 | : 10.1038/nature1 |
| 99 | 13 | fineweb_edu 99 |  The documents listed below are referenced within the subject standard but are not |
| 99 | 14 | fineweb_edu 99 | 06 by Princeton University. All rights reserved.⏎- adj. |
| 99 | 13 | finemath 4, fineweb_edu 95 |  Attribution-NonCommercial-NoDerivs 3. |
| 99 | 23 | fineweb_edu 99 | The following HTML text is provided to enhance online⏎readability. Many aspects of typography translate only awkwardly to |
| 99 | 28 | fineweb_edu 99 |  Many aspects of typography translate only awkwardly to HTML.⏎Please use the page image⏎as the authoritative form to ensure accuracy.⏎ |
| 99 | 14 | fineweb_edu 99 |  Imaging Spectroradiometer (MODIS) on NASA’s |
| 99 | 13 | cosmopedia_v2 2, finemath 1, fineweb_edu 95, wikipedia 1 | 8. doi: 10.1016/ |
| 99 | 13 | finemath 1, fineweb_edu 98 | "synopsis" may belong to another edition of this title. |
| 99 | 13 | cosmopedia_v2 9, fineweb_edu 90 | ://www.mayoclinic.org/diseases |
| 99 | 35 | finemath 90, fineweb_edu 9 | Starting with the number 180, take away 9 again and again, joining up the dots as you go. Watch out - don't join all the dots! |
| 99 | 13 | cosmopedia_v2 15, fineweb_edu 67, wikipedia 17 |  1820s and 1830s |
| 99 | 23 | fineweb_edu 99 |  no gap where plagiarism could squeeze in.Read more⏎Thanks to our free revisions, there is no way |
| 99 | 23 | fineweb_edu 99 |  on your paper until you are completely happy with the result.Read more⏎Your email is safe, as we store |
| 99 | 25 | fineweb_edu 99 |  secure, as we use only reliable payment systems.Read more⏎By sending us your money, you buy the service we provide |
| 99 | 14 | fineweb_edu 99 |  you prefer business talks to be laid out in official language.Read more |
| 99 | 13 | fineweb_edu 99 | ://www.uptodate.com/home. Accessed |
| 99 | 16 | fineweb_edu 99 |  \| ITIS \| CoL \| WoRMS \| Cloffa⏎ |
| 99 | 27 | fineweb_edu 99 |  questions or suggestions on what is shown on this page, please provide us with feedback so that we can correct or extend the information provided\| |
| 99 | 33 | fineweb_edu 99 | . A person viewing it online may make one printout of the material and may use that printout only for his or her personal, non-commercial reference. |
| 99 | 13 | finemath 1, fineweb_edu 98 |  Essays website then please click on the link below to request removal: |
| 99 | 13 | cosmopedia_v2 1, finemath 3, fineweb_edu 28, stack_edu 7, wikipedia 60 | 3, 2004, 2005 |
| 99 | 13 | cosmopedia_v2 1, finemath 2, fineweb_edu 33, stack_edu 7, wikipedia 56 | 4, 2005, 2006 |
| 99 | 13 | cosmopedia_v2 1, finemath 4, fineweb_edu 16, stack_edu 6, wikipedia 72 | 9, 2010, 2011 |
| 99 | 13 | cosmopedia_v2 3, finemath 2, fineweb_edu 24, stack_edu 7, wikipedia 63 | , 2011, 2012, |
| 99 | 13 | fineweb_edu 99 | .⏎This work is licensed under a Creative Commons Attribution-Non |
| 99 | 13 | cosmopedia_v2 1, finemath 2, fineweb_edu 96 | 0. doi:10.1111/j |
| 99 | 13 | finemath 1, fineweb_edu 97, openstax 1 | /10.1136/bmj. |
| 99 | 14 | fineweb_edu 99 |  than the mean length of synodic month, but it is still  |
| 99 | 16 | fineweb_edu 99 |  since the true anomaly gets closer to the value of New Moon at point of |
| 99 | 13 | cosmopedia_v2 2, finemath 2, fineweb_edu 86, openstax 7, stack_edu 2 | .nih.gov/pmc/articles/PMC2 |
| 99 | 13 | fineweb_edu 94, wikipedia 5 |  had a female householder with no husband present, and 2 |
| 99 | 15 | fineweb_edu 99 |  Scholarship Online requires a subscription or purchase to access the full text of books |
| 99 | 17 | fineweb_edu 99 |  Public users can however freely search the site and view the abstracts and keywords for each |
| 99 | 13 | fineweb_edu 99 |  and view the abstracts and keywords for each book and chapter. |
| 99 | 15 | fineweb_edu 99 | .⏎If you think you should have access to this title, please contact |
| 99 | 13 | fineweb_edu 99 |  Goddard Space Flight Center in Greenbelt, Md. |
| 99 | 13 | cosmopedia_v2 2, finemath 2, fineweb_edu 93, openstax 2 | 10.1371/journal.pmed. |
| 99 | 15 | fineweb_edu 99 |  public domain: Chisholm, Hugh, ed. (19 |
| 99 | 13 | finemath 1, fineweb_edu 98 | m, Hugh, ed. (1911). " |
| 99 | 20 | fineweb_edu 99 | ⏎Articles from Britannica encyclopedias for elementary and high school students.⏎- |
| 99 | 18 | fineweb_edu 99 |  is for information only and should not be used for the diagnosis or treatment of medical conditions. |
| 99 | 14 | cosmopedia_v2 10, finemath 3, fineweb_edu 16, stack_edu 69, wikipedia 1 | ?xml version="1.0" encoding="UTF-8 |
| 99 | 13 | cosmopedia_v2 28, fineweb_edu 66, openstax 1, wikipedia 4 |  1700s and 1800s |
| 99 | 13 | cosmopedia_v2 2, finemath 80, fineweb_edu 6, openstax 3, stack_edu 8 |  + 2 + 3 + 4 + 5 + |
| 99 | 19 | fineweb_edu 99 |  based on models⏎Preferred temperature (Ref. 115969⏎): |
| 99 | 72 | finemath 90, fineweb_edu 9 | This is a very rough estimate, based on a speaking rate of half a second every third order of magnitude. If you speak quickly, you could probably say any randomly-chosen number between one and a thous |
| 99 | 18 | finemath 90, fineweb_edu 9 |  do not count involuntary pauses, bathroom breaks or the necessity of sleep in our calculation |
| 99 | 14 | finemath 93, fineweb_edu 6 | Can you find the values at the vertices when you know the values on |
| 99 | 14 | finemath 91, fineweb_edu 8 |  think deeply about the context and extend their ability to. . . . |
| 99 | 29 | finemath 83, fineweb_edu 16 | ABCDEFGH is a 3 by 3 by 3 cube. Point P is 1/3 along AB (that is AP |
| 99 | 28 | finemath 83, fineweb_edu 16 |  PB = 1 : 2), point Q is 1/3 along GH and point R is 1/3 along ED. |
| 99 | 13 | finemath 88, fineweb_edu 11 | Use your addition and subtraction skills, combined with some strategic thinking, |
| 99 | 13 | cosmopedia_v2 4, finemath 39, fineweb_edu 27, stack_edu 29 | 3,14,15,16,17 |
| 99 | 13 | cosmopedia_v2 73, finemath 4, fineweb_edu 22 |  red, orange, yellow, green, blue, indigo, |
| 99 | 13 | cosmopedia_v2 2, fineweb_edu 95, stack_edu 1, wikipedia 1 | /10.1073/pnas.1 |
| 99 | 14 | cosmopedia_v2 5, finemath 1, fineweb_edu 11, stack_edu 82 | -01-01 00:00:0 |
| 99 | 13 | finemath 5, fineweb_edu 87, stack_edu 6, wikipedia 1 | ://dx.doi.org/10.100 |
| 99 | 13 | cosmopedia_v2 1, finemath 62, fineweb_edu 9, openstax 2, stack_edu 21, wikipedia 4 |  43, 44, 45,  |
| 99 | 13 | cosmopedia_v2 2, finemath 66, fineweb_edu 10, stack_edu 15, wikipedia 6 | 5, 6, 8, 9, 1 |
| 99 | 13 | cosmopedia_v2 1, finemath 93, fineweb_edu 2, stack_edu 3 |  1 1 1 1 0 0  |
| 99 | 13 | cosmopedia_v2 8, finemath 8, fineweb_edu 19, stack_edu 61, wikipedia 3 | http://www.w3.org/1999 |
| 99 | 13 | cosmopedia_v2 1, finemath 80, fineweb_edu 3, stack_edu 15 | 4285714285714 |
| 99 | 13 | cosmopedia_v2 3, finemath 63, fineweb_edu 12, openstax 1, stack_edu 20 | , 30, 31, 32, |
| 99 | 13 | cosmopedia_v2 4, finemath 72, fineweb_edu 7, stack_edu 16 | , 35, 40, 45, |
| 99 | 25 | finemath 94, fineweb_edu 5 |  shape comprises four semi-circles. What is the relationship between the area of the shaded region and the area of the circle |
| 99 | 16 | finemath 94, fineweb_edu 5 |  area of the shaded region and the area of the circle on AB as diameter? |
| 99 | 14 | finemath 96, fineweb_edu 3 | Show that if you add 1 to the product of four consecutive numbers |
| 99 | 13 | cosmopedia_v2 5, finemath 19, fineweb_edu 23, stack_edu 52 | 0, 100, 200,  |
| 99 | 18 | fineweb_edu 1, wikipedia 98 |  Ayling & Geoffrey Cox, Collins Guide to the Sea Fishes of New Zealand, |
| 99 | 17 | finemath 94, fineweb_edu 5 |  Can you swap the frogs and toads in as few slides and jumps as possible? |
| 99 | 13 | cosmopedia_v2 1, finemath 71, fineweb_edu 11, openstax 2, stack_edu 12, wikipedia 2 | , 36, 37, 38, |
| 99 | 13 | cosmopedia_v2 40, finemath 41, fineweb_edu 1, stack_edu 17 | [1, 2, 3, 4,  |
| 99 | 46 | finemath 94, fineweb_edu 5 | Here are the prices for 1st and 2nd class mail within the UK. You have an unlimited number of each of these stamps. Which stamps would you need to post a parcel weighing 825g? |
| 99 | 15 | finemath 94, fineweb_edu 5 |  visited Numberland. Use the maps to work out the number of points each |
| 99 | 14 | finemath 1, fineweb_edu 1, stack_edu 97 | POSE ARE DISCLAIMED. IN NO EVENT SH |
| 99 | 13 | cosmopedia_v2 24, finemath 13, fineweb_edu 1, stack_edu 61 | 0, 1, 0], [0, 0 |
| 99 | 13 | cosmopedia_v2 1, finemath 94, fineweb_edu 3, stack_edu 1 |  1 0 0 1 1 0  |
| 99 | 20 | finemath 95, fineweb_edu 4 | It can be written as a sum of positive squares in only one way, i.e.,  |
| 99 | 13 | cosmopedia_v2 99 |  dive into this fascinating world together!⏎⏎First, let's talk |
| 99 | 13 | cosmopedia_v2 99 | ?⏎⏎Bob: Yeah, I think so. Aren't |
| 99 | 13 | cosmopedia_v2 99 | ### Conclusion⏎⏎In this chapter, we have explored the concepts of |
| 99 | 13 | cosmopedia_v2 99 | ⏎⏎```python⏎import matplotlib.pyplot as plt⏎⏎plt. |
| 99 | 14 | cosmopedia_v2 99 |  that are designed to recognize patterns. They interpret sensory data through a kind |
| 99 | 13 | cosmopedia_v2 95, finemath 1, stack_edu 3 | , 10, 100)⏎y = |
| 99 | 13 | cosmopedia_v2 99 | ⏎⏎By following these steps, you'll be well-equipped |
| 99 | 13 | cosmopedia_v2 95, finemath 1, stack_edu 3 | arr = np.array([1, 2, 3 |
| 99 | 13 | cosmopedia_v2 99 |  (Hölzel et al., 2011 |
| 99 | 13 | cosmopedia_v2 10, stack_edu 89 | =lambda x: x[1], reverse=True)⏎ |
| 99 | 13 | cosmopedia_v2 39, stack_edu 60 | _selection import train_test_split⏎from sklearn.preprocessing |
| 99 | 13 | cosmopedia_v2 99 | . So let's dive right in!⏎⏎First, let's |
| 99 | 13 | cosmopedia_v2 99 |  a small town named Harmonyville, lived two best friends - Benny the |
| 99 | 13 | cosmopedia_v2 99 | ⏎```⏎⏎### Conclusion⏎⏎In this unit, we have learned |
| 99 | 13 | cosmopedia_v2 99 |  Importing Libraries⏎⏎First, we need to import the necessary libraries |
| 99 | 13 | cosmopedia_v2 99 |  we begin, let's cover some essential basics:⏎⏎### Understanding |
| 99 | 13 | cosmopedia_v2 99 |  end of this unit, you'll have a better understanding of how |
| 99 | 13 | cosmopedia_v2 99 | 's break it down together.⏎⏎First, let's talk about |
| 99 | 13 | cosmopedia_v2 99 | In this unit, we will explore how to visualize data using Python |
| 99 | 13 | cosmopedia_v2 45, finemath 1, stack_edu 53 | import cv2⏎import numpy as np⏎import matplotlib.pyplot |
| 99 | 13 | cosmopedia_v2 23, finemath 2, stack_edu 74 | ⏎from sklearn.metrics import accuracy_score⏎from sklearn. |
| 99 | 13 | cosmopedia_v2 99 | ⏎⏎### Importing Libraries⏎⏎Before we begin, let's ensure |
| 99 | 13 | cosmopedia_v2 99 |  Importing Libraries⏎⏎Before we begin, let's ensure we have |
| 99 | 13 | cosmopedia_v2 99 | . In this unit, we will delve into the fascinating world of |
| 99 | 13 | cosmopedia_v2 99 | In this unit, we will explore a piece of Python code that |
| 99 | 13 | cosmopedia_v2 22, finemath 13, stack_edu 64 | 1, 0, 0], [0, 1 |
| 99 | 13 | cosmopedia_v2 4, stack_edu 95 |  == '__main__':⏎    app.run(debug=True |
| 99 | 13 | cosmopedia_v2 23, stack_edu 76 |  tf.train.GradientDescentOptimizer(learning |
| 99 | 13 | cosmopedia_v2 6, finemath 1, stack_edu 92 | , (0, 0, 255),  |
| 99 | 13 | cosmopedia_v2 3, stack_edu 96 |  = nn.Sequential(⏎            nn.Conv2d |
| 99 | 13 | cosmopedia_v2 13, stack_edu 86 |  torch.cuda.is_available() else "cpu")⏎ |
| 99 | 14 | cosmopedia_v2 99 |  haven't installed these libraries yet, you can do so using pip: |
| 99 | 13 | cosmopedia_v2 3, finemath 5, stack_edu 91 |  '4', '5', '6', '7', ' |
| 99 | 13 | cosmopedia_v2 4, stack_edu 95 |     def __init__(self):⏎        pass⏎⏎    @ |
| 99 | 14 | cosmopedia_v2 2, stack_edu 97 | (self):⏎        with self.assertRaises(ValueError):⏎            |
| 99 | 13 | cosmopedia_v2 1, stack_edu 98 |  except Exception as e:⏎        print(e)⏎        |
| 99 | 13 | cosmopedia_v2 1, stack_edu 98 | ⏎    )⏎⏎    parser.add_argument(⏎        |
| 99 | 15 | finemath 99 |  via Reddit, Google+, Twitter, or Facebook⏎⏎Have something to add? |
| 99 | 13 | finemath 99 | ⏎⏎What is the same and what is different about these circle questions |
| 99 | 13 | finemath 99 |  different about these circle questions? What connections can you make?⏎⏎ |
| 99 | 14 | finemath 99 | ⏎⏎##### Age 11 to 18 Challenge Level:⏎⏎ |
| 99 | 15 | finemath 99 | ⏎• Sum of Digits 25⏎• Digital Root 7 |
| 99 | 13 | finemath 99 | 2 are even, and 2 are odd). The sum of |
| 99 | 19 | finemath 99 | • Prime⏎• Deficient⏎⏎• Polite⏎⏎• Prime Power⏎• Square Free⏎⏎ |
| 99 | 15 | finemath 99 |  Challenge Level:⏎⏎How many triangles can you make on the 3 by |
| 99 | 13 | finemath 99 | ``    ``public` `static` `void` `Main |
| 99 | 13 | finemath 99 | 6. Sign up to view the full document.⏎⏎View Full |
| 99 | 23 | finemath 99 | ⏎⏎### Summing Consecutive Numbers⏎⏎##### Stage: 3 Challenge Level:⏎⏎Many numbers can be expressed |
| 99 | 15 | finemath 99 | : 3 Challenge Level:⏎⏎A little bit of algebra explains this ' |
| 99 | 15 | finemath 99 |  Challenge Level:⏎⏎This addition sum uses all ten digits 0,  |
| 99 | 15 | finemath 99 | : 3 Challenge Level:⏎⏎Choose any 3 digits and make a |
| 99 | 15 | finemath 99 | : 2 Challenge Level:⏎⏎What do the digits in the number fifteen |
| 99 | 16 | finemath 99 |  Challenge Level:⏎⏎The Scot, John Napier, invented these strips about  |
| 99 | 13 | finemath 99 |  Help⏎Replies⏎1⏎Views⏎1K⏎• Introductory |
| 99 | 13 | finemath 99 |  1000+ Multiple Choice Questions and Answers.⏎⏎ |
| 99 | 13 | finemath 99 |  & Promotions in June⏎Open Detailed Calendar⏎⏎# What is the |
| 99 | 23 | finemath 99 |  number of primes less than or equal to n r2 0 The number of ways n can be represented as the |
| 99 | 16 | finemath 99 |  Challenge Level:⏎⏎If you have three circular objects, you could arrange them so |
| 99 | 16 | finemath 99 | ⏎⏎### Prison Cells⏎⏎##### Stage: 2 Challenge Level:⏎⏎There are |
| 99 | 14 | finemath 99 | ##### Stage: 2 Challenge Level:⏎⏎There are 78 |
| 99 | 15 | finemath 99 |  Challenge Level:⏎⏎Ten cards are put into five envelopes so that there |
| 99 | 15 | finemath 99 |  Challenge Level:⏎⏎Choose four consecutive whole numbers. Multiply the first and last |
| 99 | 16 | finemath 99 |  Challenge Level:⏎⏎ABC is an equilateral triangle and P is a point in the |
| 99 | 13 | finemath 99 |  Prove that CP must be less than 10 cm.⏎⏎ |
| 99 | 15 | finemath 99 | ⏎⏎• Arithmetic⏎• Abundant⏎⏎• Polite⏎• Practical |
| 99 | 18 | finemath 99 |  5⏎5⏎6. 6⏎6⏎7. 7⏎7 |
| 99 | 15 | finemath 99 |  = ``sizeof``(arr) / ``sizeof``(arr[0 |
| 99 | 13 | finemath 26, stack_edu 73 | ⏎#     def __init__(self, val=0, |
| 99 | 28 | finemath 99 | 're on a roll. Keep up the good work!⏎⏎Replay⏎Your next lesson will play in 10 seconds⏎•  |
| 99 | 13 | finemath 99 | 7 × 104. The sum of its digits is |
| 99 | 16 | finemath 99 | . The sum of its digits is 20. It has a total of |
| 99 | 16 | finemath 99 | ⏎• Sum of Digits 20⏎• Digital Root 2⏎⏎ |
| 99 | 13 | finemath 99 | ⏎S⏎L⏎1⏎1⏎1⏎1⏎ |
| 99 | 13 | finemath 99 | ###### Events & Promotions in June⏎Open Detailed Calendar⏎⏎# Is |
| 99 | 16 | finemath 99 | . The sum of its digits is 17. It has a total of |
| 99 | 16 | finemath 99 | ⏎• Sum of Digits 17⏎• Digital Root 8⏎⏎ |
| 99 | 115 | finemath 99 |  to ensure proper formatting.⏎2 \times 3 $2 \times 3$⏎2^{34} $2^{34}$⏎a_{i-1} $a_{i-1}$⏎\frac{2}{3} $\frac{2}{3}$⏎\sqrt{2} $\sqrt{2}$⏎\sum_{i=1}^3 $\sum_{i=1}^3$⏎\sin \theta $\sin \theta$⏎\boxed{123}  |
| 99 | 13 | finemath 99 |  algebra problems and provides step-by-step explanations!⏎⏎ Algebra |
| 99 | 13 | finemath 99 | ⏎Basic features⏎• Free title page and bibliography⏎• Un |
| 99 | 15 | finemath 99 | : 2 Challenge Level:⏎⏎There are 4 jugs which hold |
| 99 | 16 | finemath 99 | . The sum of its digits is 23. It has a total of |
| 99 | 14 | finemath 99 |  device with a "narrow" screen width (i.e. |
| 99 | 13 | finemath 99 | ` `#include ` `using` `namespace` ` |
| 99 | 20 | finemath 99 | how to know photocatalytic properties of tio2 nanoparticles...what to do now⏎ |
| 99 | 21 | finemath 99 | ⏎it is a goid question and i want to know the answer as well⏎Maciej⏎ |
| 99 | 13 | finemath 99 |  pairs of Flibbins safely to. . . .⏎⏎### |
| 99 | 13 | finemath 99 | .1⏎⏎### Cube⏎⏎Length = n⏎ Surface area  |
| 99 | 15 | finemath 99 |  quality solutions. Please rate us to serve you better.⏎Related Videos |
| 99 | 19 | finemath 99 | ⏎Status: QA & VA Forum Moderator⏎Joined: 11 Jun 2 |
| 99 | 17 | finemath 99 |  QUESTIONS⏎⏎How to use Search Function in GMAT Club \| Rules for Posting |
| 99 | 13 | finemath 12, openstax 87 | 16.⏎17.⏎18.⏎1 |
| 99 | 14 | stack_edu 99 |         """⏎        :type s: str⏎        :rtype: |
| 99 | 13 | stack_edu 99 | ⏎from sklearn.model_selection import train_test_split |
| 99 | 13 | stack_edu 99 |  governing permissions and⏎# limitations under the License.⏎#⏎ |
| 99 | 13 | stack_edu 99 | # coding=utf-8⏎# Copyright 202 |
| 99 | 13 | stack_edu 99 |   Licensed under the Apache License, Version 2.0 ( |
| 99 | 14 | stack_edu 99 | #⏎# @lc app=leetcode.cn id= |
| 99 | 13 | stack_edu 99 |  """⏎⏎    def __init__(self):⏎        self._ |
| 99 | 13 | stack_edu 99 | ⏎from selenium.webdriver.support.ui import WebD |
| 99 | 13 | stack_edu 99 | path = os.path.dirname(os.path.abs |
| 99 | 14 | stack_edu 99 |  software⏎#    distributed under the License is distributed on an "AS |
| 99 | 13 | wikipedia 99 | ⏎20th-century American male writers⏎20th |
| 99 | 14 | wikipedia 99 |  to the Journal Citation Reports, the journal has a 20 |
| 99 | 13 | wikipedia 99 |  votes.⏎⏎Election 2008 ⏎⏎General |
| 99 | 15 | wikipedia 99 | ⏎⏎General elections were held on 18 Feb 2008 |
| 99 | 22 | wikipedia 99 |  of the family Mordellidae, which is part of the superfamily Tenebrionoidea |
| 99 | 14 | wikipedia 99 |  of the superfamily Tenebrionoidea. It was |
| 99 | 13 | wikipedia 99 | end charts⏎⏎Certifications⏎⏎Release history⏎⏎References⏎⏎ |
| 99 | 13 | wikipedia 99 | ⏎Cyclists at the 1952 Summer Olympics |
| 99 | 13 | wikipedia 99 |  District, Bandar Abbas County, Hormozgan Province, |
| 99 | 13 | wikipedia 99 |  birth missing (living people)⏎21st-century American |
| 99 | 13 | openstax 99 | ⏎MEDIA⏎Access these online resources for additional instruction and |
| 98 | 13 | fineweb_edu 98 | . New York: Robert Appleton Company, 190 |
| 98 | 24 | fineweb_edu 98 | ⏎2. Referenced Documents (purchase separately) The documents listed below are referenced within the subject standard but are |
| 98 | 13 | finemath 22, fineweb_edu 76 |  is a participant in the Amazon Services LLC Associates Program, an |
| 98 | 13 | cosmopedia_v2 2, finemath 53, fineweb_edu 13, stack_edu 29, wikipedia 1 | , 8, 7, 6, 5, |
| 98 | 13 | cosmopedia_v2 1, finemath 1, fineweb_edu 96 |  a substitute for professional medical advice, diagnosis, or treatment. Always |
| 98 | 33 | finemath 12, fineweb_edu 86 | Any content, trademark/s, or other material that might be found on this site that is not this site property remains the copyright of its respective owner/s. |
| 98 | 13 | fineweb_edu 98 |  cameras were designed, developed and assembled at JPL. The imaging |
| 98 | 18 | fineweb_edu 98 | ⏎Sorry, no etymologies found.⏎Sorry, no example sentences found. |
| 98 | 13 | fineweb_edu 98 |  that they have no competing interests.⏎Springer Nature remains neutral |

### 100-999 documents (10,875 passages, top 200 shown)

| Docs | Tokens | Sources | Text |
|---|---|---|---|
| 998 | 19 | finemath 998 |  topic is locked. If you want to discuss this question please re-post it in the respective |
| 996 | 13 | stack_edu 996 | /env python⏎# -*- coding: utf-8 -*-⏎⏎ |
| 994 | 13 | cosmopedia_v2 2, finemath 830, fineweb_edu 125, openstax 23, stack_edu 12, wikipedia 2 |  5 6 7 8 9 10 |
| 994 | 13 | finemath 994 | ⏎⏎1. 👍 0⏎2. 👎 0⏎ |
| 990 | 13 | finemath 990 | This topic is locked. If you want to discuss this question please |
| 989 | 13 | finemath 989 |  this question please re-post it in the respective forum.⏎⏎ |
| 983 | 13 | cosmopedia_v2 10, finemath 87, fineweb_edu 879, openstax 1, stack_edu 4, wikipedia 2 | . doi:10.1016/j. |
| 980 | 18 | finemath 980 | This preview shows pages 1–3. Sign up to view the full content.⏎⏎ |
| 979 | 13 | cosmopedia_v2 84, finemath 538, fineweb_edu 104, openstax 15, stack_edu 227, wikipedia 11 | , 6, 7, 8, 9, |
| 979 | 14 | finemath 979 | 1. 👍 0⏎2. 👎 0⏎3. |
| 977 | 13 | cosmopedia_v2 84, stack_edu 893 | ⏎⏎if __name__ == "__main__":⏎    main() |
| 975 | 13 | stack_edu 975 | .⏎#⏎# Licensed under the Apache License, Version  |
| 974 | 13 | finemath 974 | ⏎⏎This preview shows pages 1–3. Sign up to |
| 972 | 13 | cosmopedia_v2 26, finemath 32, fineweb_edu 838, openstax 38, stack_edu 37, wikipedia 1 | ://www.ncbi.nlm.nih.gov/ |
| 972 | 30 | fineweb_edu 972 | ⏎What do you find interesting about this word or phrase?⏎Comments that don't adhere to our Community Guidelines may be moderated or removed. |
| 972 | 13 | finemath 918, fineweb_edu 31, stack_edu 23 |  - - - - - - - - - - - -⏎ |
| 972 | 15 | finemath 972 |  👍 0⏎2. 👎 0⏎3. 👁  |
| 965 | 13 | cosmopedia_v2 5, stack_edu 960 |  __init__(self, *args, **kwargs):⏎        |
| 964 | 13 | openstax 964 | ⏎LEARNING OBJECTIVES⏎By the end of this section, you |
| 957 | 13 | finemath 957 | gmatclub.com/AppTrack⏎⏎ It is currently 2 |
| 956 | 13 | finemath 1, stack_edu 955 | /env python⏎# -*- coding: utf-8 -*-⏎ |
| 947 | 18 | finemath 947 | This preview shows pages 1–2. Sign up to view the full content.⏎⏎ |
| 945 | 13 | finemath 945 | ⏎⏎This preview shows pages 1–2. Sign up to |
| 943 | 16 | finemath 943 | ⏎⏎Question Stats:⏎⏎0% (00:00) correct  |
| 935 | 13 | cosmopedia_v2 9, stack_edu 926 |     def __len__(self):⏎        return len(self |
| 933 | 13 | finemath 933 | )⏎⏎Question Stats:⏎⏎0% (00:0 |
| 930 | 13 | finemath 930 | 0) correct 0% (00:00) |
| 927 | 13 | cosmopedia_v2 114, finemath 494, fineweb_edu 106, openstax 9, stack_edu 196, wikipedia 8 | , 7, 8, 9, 10 |
| 921 | 14 | finemath 2, fineweb_edu 14, stack_edu 905 | PLIED, INCLUDING BUT NOT LIMITED |
| 921 | 13 | cosmopedia_v2 921 | ⏎⏎```python⏎import numpy as np⏎import matplotlib.pyplot |
| 917 | 15 | finemath 3, fineweb_edu 6, stack_edu 908 |  SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY |
| 917 | 14 | finemath 917 | :00) correct 0% (00:00 |
| 917 | 18 | finemath 917 | :⏎⏎(N/A)⏎⏎Question Stats:⏎⏎0% (00: |
| 916 | 13 | finemath 3, fineweb_edu 9, stack_edu 904 | ission is hereby granted, free of charge, to any person |
| 915 | 17 | finemath 915 | 0% (00:00) correct 0% (00: |
| 914 | 13 | finemath 3, fineweb_edu 6, stack_edu 905 |  PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND |
| 914 | 13 | stack_edu 914 |  specific language governing permissions and⏎# limitations under the License.⏎ |
| 913 | 13 | finemath 3, fineweb_edu 6, stack_edu 904 | VIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, |
| 913 | 13 | finemath 913 |  -1 Returns the parity of Ω(n), such that λ |
| 912 | 13 | finemath 912 |  × 104. The sum of its digits is  |
| 912 | 13 | finemath 912 | ⏎• Number length 5⏎• Sum of Digits  |
| 911 | 13 | finemath 2, fineweb_edu 14, stack_edu 895 | ED, INCLUDING BUT NOT LIMITED TO |
| 907 | 15 | openstax 907 | LEARNING OBJECTIVES⏎By the end of this section, you will be able |
| 904 | 13 | finemath 3, fineweb_edu 9, stack_edu 892 | NESS FOR A PARTICULAR PURPOSE AND |
| 903 | 13 | cosmopedia_v2 296, finemath 7, fineweb_edu 1, stack_edu 599 | from sklearn.model_selection import train_test_split⏎ |
| 902 | 23 | finemath 759, fineweb_edu 143 |  for your information and personal use and may not be sold / licensed / shared on other websites without getting consent from its |
| 902 | 13 | openstax 902 |  Objectives⏎By the end of this section, you will be able |
| 901 | 18 | finemath 759, fineweb_edu 142 |  Policy: Content on the Website is provided to you AS IS for your information and personal use |
| 901 | 14 | finemath 758, fineweb_edu 143 |  / licensed / shared on other websites without getting consent from its author. |
| 901 | 21 | finemath 758, fineweb_edu 143 |  for some reason you are not able to download a presentation, the publisher may have deleted the file from their |
| 900 | 14 | finemath 758, fineweb_edu 142 |  a presentation, the publisher may have deleted the file from their server. |
| 899 | 13 | finemath 758, fineweb_edu 141 | Download Policy: Content on the Website is provided to you AS IS |
| 899 | 13 | finemath 899 | ...⏎⏎This preview shows pages 1–3. Sign up |
| 898 | 18 | finemath 759, fineweb_edu 139 |  is provided to you AS IS for your information and personal use and may not be sold / |
| 898 | 15 | finemath 758, fineweb_edu 140 |  downloading, if for some reason you are not able to download a presentation, |
| 898 | 13 | finemath 2, fineweb_edu 9, stack_edu 887 | , INCLUDING BUT NOT LIMITED TO THE |
| 897 | 15 | finemath 895, fineweb_edu 2 |  and even share my old projects, papers, and lecture notes with other students |
| 896 | 13 | finemath 895, fineweb_edu 1 |  materials to help me move forward and get everything together on time. |
| 896 | 33 | finemath 895, fineweb_edu 1 |  can find study resources for nearly all my courses, get online help from tutors 24/7, and even share my old projects, papers, and lecture notes |
| 895 | 37 | finemath 895 |  students are saying⏎⏎• As a current student on this bumpy collegiate pathway, I stumbled upon Course Hero, where I can find study resources for nearly all my courses, get online |
| 895 | 23 | finemath 895 |  my old projects, papers, and lecture notes with other students.⏎⏎Kiran Temple University Fox School of Business |
| 895 | 22 | finemath 895 | 17, Course Hero Intern⏎⏎• I cannot even describe how much Course Hero helped me this summer. It |
| 895 | 44 | finemath 895 | s truly become something I can always rely on and help me. In the end, I was not only able to survive summer classes, but I was able to thrive thanks to Course Hero.⏎⏎Dana University of Pennsylvania |
| 895 | 14 | finemath 895 | 17, Course Hero Intern⏎⏎• The ability to access any university |
| 895 | 22 | finemath 895 | s resources through Course Hero proved invaluable in my case. I was behind on Tulane coursework and actually used UCLA |
| 895 | 13 | finemath 895 | s materials to help me move forward and get everything together on time |
| 895 | 18 | finemath 895 |  to help me move forward and get everything together on time.⏎⏎Jill Tulane University |
| 894 | 13 | cosmopedia_v2 408, finemath 10, fineweb_edu 1, stack_edu 475 | ⏎import matplotlib.pyplot as plt⏎import numpy as np⏎ |
| 893 | 13 | finemath 893 | )⏎⏎### Multiplication⏎⏎n×y⏎ n×2  |
| 893 | 15 | finemath 893 | ⏎⏎### Nth Root⏎⏎y√n⏎ 2√n  |
| 892 | 13 | cosmopedia_v2 112, finemath 446, fineweb_edu 108, openstax 9, stack_edu 208, wikipedia 9 | 6, 7, 8, 9, 1 |
| 889 | 13 | cosmopedia_v2 282, finemath 100, fineweb_edu 18, stack_edu 488, wikipedia 1 |  [1, 2, 3, 4,  |
| 888 | 13 | finemath 3, fineweb_edu 9, stack_edu 876 |  is hereby granted, free of charge, to any person obtaining |
| 888 | 25 | finemath 888 |  students.⏎⏎Kiran Temple University Fox School of Business ‘17, Course Hero Intern⏎⏎• I cannot even describe |
| 888 | 25 | finemath 888 |  even describe how much Course Hero helped me this summer. It’s truly become something I can always rely on and help me |
| 888 | 25 | finemath 888 |  thrive thanks to Course Hero.⏎⏎Dana University of Pennsylvania ‘17, Course Hero Intern⏎⏎• The ability to access |
| 888 | 25 | finemath 888 | , Course Hero Intern⏎⏎• The ability to access any university’s resources through Course Hero proved invaluable in my case. I |
| 888 | 25 | finemath 888 | . I was behind on Tulane coursework and actually used UCLA’s materials to help me move forward and get everything together on |
| 888 | 19 | finemath 888 |  get everything together on time.⏎⏎Jill Tulane University ‘16, Course Hero Intern |
| 887 | 25 | finemath 749, fineweb_edu 138 |  / shared on other websites without getting consent from its author.While downloading, if for some reason you are not able to download |
| 886 | 13 | cosmopedia_v2 5, finemath 10, fineweb_edu 851, openstax 6, stack_edu 9, wikipedia 5 | 10.1371/journal.pone. |
| 884 | 13 | cosmopedia_v2 5, finemath 10, fineweb_edu 849, openstax 6, stack_edu 9, wikipedia 5 | 0.1371/journal.pone.0 |
| 884 | 13 | finemath 884 | ⏎⏎0% (00:00) correct 0 |
| 882 | 13 | cosmopedia_v2 80, finemath 467, fineweb_edu 101, openstax 9, stack_edu 215, wikipedia 10 |  6, 7, 8, 9,  |
| 882 | 13 | finemath 882 | ?⏎Submit⏎Still have questions?⏎Related questions⏎⏎ |
| 874 | 13 | finemath 857, fineweb_edu 6, stack_edu 11 | 4 5 6 7 8 9 0 |
| 870 | 13 | finemath 2, fineweb_edu 9, stack_edu 859 |  INCLUDING BUT NOT LIMITED TO THE WARRANTIES |
| 869 | 13 | finemath 3, fineweb_edu 9, stack_edu 857 |  LIABLE FOR ANY CLAIM, DAMAGES OR |
| 869 | 13 | cosmopedia_v2 29, finemath 7, fineweb_edu 7, stack_edu 826 | 255, 255, 255 |
| 869 | 13 | finemath 869 |  1 Returns the parity of Ω(n), such that λ |
| 866 | 13 | cosmopedia_v2 11, finemath 569, fineweb_edu 42, stack_edu 244 | 1,2,3,4,5,6,7 |
| 866 | 13 | finemath 854, fineweb_edu 4, stack_edu 8 |  5 6 7 8 9 0  |
| 861 | 13 | finemath 2, fineweb_edu 10, stack_edu 849 | ONINFRINGEMENT. IN NO EVENT SHALL |
| 859 | 16 | finemath 2, fineweb_edu 9, stack_edu 848 | ARTICULAR PURPOSE AND NONINFRINGEMENT. |
| 859 | 13 | finemath 859 | ...⏎⏎This preview shows pages 1–2. Sign up |
| 858 | 13 | finemath 3, fineweb_edu 9, stack_edu 846 |  BE LIABLE FOR ANY CLAIM, DAMAGES |
| 857 | 13 | finemath 2, fineweb_edu 9, stack_edu 846 |  PARTICULAR PURPOSE AND NONINFR |
| 857 | 13 | finemath 1, fineweb_edu 10, stack_edu 846 | , WHETHER IN AN ACTION OF CONTRACT, |
| 856 | 13 | finemath 2, fineweb_edu 9, stack_edu 845 |  A PARTICULAR PURPOSE AND NONIN |
| 856 | 13 | finemath 3, fineweb_edu 9, stack_edu 844 | ABLE FOR ANY CLAIM, DAMAGES OR OTHER |
| 855 | 13 | finemath 2, fineweb_edu 9, stack_edu 844 |  FOR A PARTICULAR PURPOSE AND NON |
| 855 | 13 | finemath 3, fineweb_edu 9, stack_edu 843 | TRACT, TORT OR OTHERWISE, ARISING |
| 851 | 13 | finemath 3, fineweb_edu 9, stack_edu 839 | CLUDING BUT NOT LIMITED TO THE WARRANTIES OF |
| 849 | 13 | finemath 3, fineweb_edu 9, stack_edu 837 |  CONTRACT, TORT OR OTHERWISE, ARIS |
| 848 | 14 | finemath 848 | ⏎⏎This preview shows page 1. Sign up to view the full |
| 847 | 15 | finemath 847 |  preview shows page 1. Sign up to view the full content.⏎⏎ |
| 846 | 13 | finemath 2, fineweb_edu 9, stack_edu 835 |  hereby granted, free of charge, to any person obtaining a |
| 845 | 13 | openstax 845 | Learning Objectives⏎By the end of this section, you will be |
| 844 | 13 | finemath 2, fineweb_edu 10, stack_edu 832 |  NONINFRINGEMENT. IN NO EVENT SH |
| 842 | 13 | openstax 842 | ⏎Learning Objectives⏎By the end of this section, you will |
| 841 | 13 | finemath 2, fineweb_edu 9, stack_edu 830 | ESS FOR A PARTICULAR PURPOSE AND N |
| 838 | 13 | finemath 2, fineweb_edu 9, stack_edu 827 | INFRINGEMENT. IN NO EVENT SHALL THE |
| 836 | 13 | finemath 2, fineweb_edu 9, stack_edu 825 | RIGHT HOLDERS BE LIABLE FOR ANY CLAIM, |
| 836 | 13 | finemath 1, fineweb_edu 9, stack_edu 826 | ABILITY, WHETHER IN AN ACTION OF CONTRACT |
| 836 | 13 | cosmopedia_v2 8, stack_edu 828 | ⏎⏎    def __len__(self):⏎        return len( |
| 836 | 51 | finemath 836 |  to another GMAT Club member, I have just discovered this valuable topic, yet it had no discussion for over a year. I am now bumping it up - doing my job. I think you may find it valuable (esp those r |
| 836 | 38 | finemath 836 |  to see all other topics I dig out? Follow me (click follow button on profile). You will receive a summary of all topics I bump in your profile area as well as via email. |
| 835 | 13 | finemath 2, fineweb_edu 6, stack_edu 827 | AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS |
| 835 | 17 | finemath 835 |  properties⏎⏎• Is Prime? No⏎• Number parity Even⏎• Number length  |
| 834 | 14 | finemath 2, fineweb_edu 9, stack_edu 823 | OLDERS BE LIABLE FOR ANY CLAIM, DAMAG |
| 834 | 14 | finemath 2, fineweb_edu 6, stack_edu 826 | ED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPR |
| 833 | 13 | cosmopedia_v2 2, finemath 1, fineweb_edu 2, stack_edu 828 | (socket.AF_INET, socket.SOCK_ |
| 832 | 16 | fineweb_edu 832 | ⏎The Columbia Electronic Encyclopedia, 6th ed. Copyright © 20 |
| 831 | 14 | finemath 3, fineweb_edu 9, stack_edu 819 |  ACTION OF CONTRACT, TORT OR OTHERWISE, |
| 831 | 13 | cosmopedia_v2 2, finemath 1, fineweb_edu 2, stack_edu 826 | socket(socket.AF_INET, socket.SOCK |
| 830 | 13 | cosmopedia_v2 1, finemath 2, fineweb_edu 9, stack_edu 818 |  copy, modify, merge, publish, distribute, sublicense, |
| 830 | 13 | finemath 2, fineweb_edu 9, stack_edu 819 | HETHER IN AN ACTION OF CONTRACT, TORT |
| 830 | 13 | finemath 2, fineweb_edu 10, stack_edu 818 |  OR IN CONNECTION WITH THE SOFTWARE OR THE USE |
| 829 | 13 | finemath 3, fineweb_edu 9, stack_edu 817 |  OF CONTRACT, TORT OR OTHERWISE, AR |
| 829 | 13 | finemath 2, fineweb_edu 10, stack_edu 817 |  OF OR IN CONNECTION WITH THE SOFTWARE OR THE US |
| 829 | 13 | finemath 829 | . We can also form a simple proportion to calculate the result: |
| 828 | 13 | finemath 828 |  can also convert by utilizing the inverse value of the conversion factor. |
| 827 | 13 | finemath 2, fineweb_edu 9, stack_edu 816 | THER IN AN ACTION OF CONTRACT, TORT OR |
| 827 | 20 | finemath 827 | GMAT Question of the Day - Daily to your Mailbox; hard ones only⏎⏎ It is currently  |
| 826 | 17 | finemath 826 |  also convert by utilizing the inverse value of the conversion factor. In this case 1 |
| 825 | 13 | finemath 2, fineweb_edu 9, stack_edu 814 |  HOLDERS BE LIABLE FOR ANY CLAIM, D |
| 824 | 13 | finemath 2, fineweb_edu 10, stack_edu 812 |  IN CONNECTION WITH THE SOFTWARE OR THE USE OR |
| 824 | 13 | finemath 824 |  We can also form a simple proportion to calculate the result:⏎⏎ |
| 823 | 13 | finemath 823 |  can also form a simple proportion to calculate the result:⏎⏎1 |
| 823 | 15 | finemath 823 |  conversion⏎⏎We can also convert by utilizing the inverse value of the conversion factor |
| 823 | 14 | finemath 823 | imate result⏎⏎For practical purposes we can round our final result to an |
| 823 | 16 | finemath 823 |  we can round our final result to an approximate numerical value. We can say that |
| 823 | 18 | finemath 823 |  chart⏎⏎For quick reference purposes, below is the conversion table you can use to convert from |
| 822 | 13 | finemath 2, fineweb_edu 9, stack_edu 811 | ORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY |
| 822 | 13 | finemath 2, fineweb_edu 9, stack_edu 811 |  AN ACTION OF CONTRACT, TORT OR OTHERW |
| 822 | 13 | cosmopedia_v2 2, finemath 1, fineweb_edu 2, stack_edu 817 | .socket(socket.AF_INET, socket.S |
| 821 | 13 | finemath 821 | Thanks to another GMAT Club member, I have just discovered this valuable |
| 821 | 13 | finemath 821 | Want to see all other topics I dig out? Follow me ( |
| 820 | 13 | finemath 2, fineweb_edu 9, stack_edu 809 | UTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR |
| 820 | 14 | finemath 2, fineweb_edu 9, stack_edu 809 |  COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM |
| 820 | 15 | finemath 820 | Bot!⏎⏎Thanks to another GMAT Club member, I have just discovered this |
| 820 | 25 | finemath 820 |  may find it valuable (esp those replies with Kudos).⏎⏎Want to see all other topics I dig out? Follow me |
| 820 | 22 | finemath 820 |  Product of the distinct prime numbers λ(n) -1 Returns the parity of Ω(n), such that |
| 819 | 13 | finemath 2, fineweb_edu 9, stack_edu 808 | , copy, modify, merge, publish, distribute, sublicense |
| 819 | 18 | finemath 819 | $$\newcommand{\id}{\mathrm{id}}$$ $$\newcommand{\Span}{\mathrm{span}}$$ |
| 819 | 21 | finemath 819 | newcommand{\RealPart}{\mathrm{Re}}$$ $$\newcommand{\ImaginaryPart}{\mathrm{Im}}$$ |
| 819 | 20 | finemath 819 | newcommand{\Argument}{\mathrm{Arg}}$$ $$\newcommand{\norm}[1]{\\| #1 \\|}$$ |
| 819 | 15 | finemath 819 | newcommand{\inner}[2]{\langle #1, #2 \rangle}$$ |
| 818 | 13 | finemath 2, fineweb_edu 9, stack_edu 807 |  IN AN ACTION OF CONTRACT, TORT OR OTHER |
| 815 | 13 | finemath 3, fineweb_edu 10, stack_edu 802 |  CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER |
| 814 | 13 | finemath 1, fineweb_edu 9, stack_edu 804 |  WHETHER IN AN ACTION OF CONTRACT, T |
| 812 | 13 | cosmopedia_v2 2, finemath 1, fineweb_edu 2, stack_edu 807 |  socket.socket(socket.AF_INET, socket. |
| 811 | 13 | finemath 1, fineweb_edu 9, stack_edu 801 |  PURPOSE AND NONINFRINGEMENT. IN |
| 805 | 13 | finemath 2, fineweb_edu 9, stack_edu 794 |  use, copy, modify, merge, publish, distribute, subl |
| 805 | 13 | finemath 2, fineweb_edu 9, stack_edu 794 |  OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CL |
| 805 | 13 | cosmopedia_v2 133, stack_edu 672 | (nn.Module):⏎    def __init__(self, |
| 804 | 13 | finemath 1, fineweb_edu 9, stack_edu 794 | POSE AND NONINFRINGEMENT. IN NO |
| 804 | 13 | finemath 1, fineweb_edu 10, stack_edu 793 |  AND NONINFRINGEMENT. IN NO EVENT |
| 804 | 22 | finemath 804 |  Product of the distinct prime numbers λ(n) 1 Returns the parity of Ω(n), such that |
| 803 | 13 | finemath 1, fineweb_edu 9, stack_edu 793 | SE AND NONINFRINGEMENT. IN NO EV |
| 803 | 13 | finemath 801, fineweb_edu 2 |  5 6 7 8 9 1  |
| 799 | 14 | fineweb_edu 1, wikipedia 798 |  County, Hormozgan Province, Iran. At the 20 |
| 798 | 15 | fineweb_edu 1, wikipedia 797 |  Hormozgan Province, Iran. At the 2006 census |
| 797 | 13 | cosmopedia_v2 10, finemath 531, fineweb_edu 36, stack_edu 220 | 2,3,4,5,6,7,8 |
| 797 | 15 | finemath 797 | ⏎⏎### What students are saying⏎⏎• As a current student on this b |
| 796 | 13 | finemath 3, fineweb_edu 10, stack_edu 783 |  WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS |
| 796 | 13 | openstax 796 |  for free at http://cnx.org/content/col3 |
| 793 | 13 | finemath 793 |  of n, a(n) for n = 1.. |
| 792 | 13 | finemath 2, fineweb_edu 6, stack_edu 784 |  IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR |
| 791 | 13 | finemath 791 |  I bump in your profile area as well as via email.⏎ |
| 790 | 13 | cosmopedia_v2 4, stack_edu 786 | ⏎    """⏎⏎    def __init__(self):⏎        |
| 789 | 13 | finemath 789 |  positive divisors (out of which 0 are even, and  |
| 786 | 23 | fineweb_edu 786 |  Encyclopedia, 6th ed. Copyright © 2012, Columbia University Press. All rights reserved. |
| 785 | 13 | cosmopedia_v2 381, fineweb_edu 280, openstax 5, wikipedia 119 | 1960s and early 1970s |
| 782 | 14 | finemath 2, fineweb_edu 9, stack_edu 771 |  LIMITED TO THE WARRANTIES OF MERCHANTABILITY, |
| 781 | 13 | finemath 2, fineweb_edu 9, stack_edu 770 | by granted, free of charge, to any person obtaining a copy |
| 781 | 14 | finemath 3, fineweb_edu 10, stack_edu 768 | NECTION WITH THE SOFTWARE OR THE USE OR OTHER DEAL |
| 779 | 13 | cosmopedia_v2 379, fineweb_edu 275, openstax 5, wikipedia 120 |  1960s and early 1970 |
| 777 | 13 | finemath 2, fineweb_edu 9, stack_edu 766 |  NOT LIMITED TO THE WARRANTIES OF MERCHANT |
| 777 | 13 | finemath 3, fineweb_edu 9, stack_edu 765 | ACT, TORT OR OTHERWISE, ARISING FROM |
| 777 | 13 | finemath 3, fineweb_edu 10, stack_edu 764 |  THE SOFTWARE OR THE USE OR OTHER DEALINGS IN |
| 777 | 14 | finemath 775, fineweb_edu 2 | % (00:00) wrong based on 0 sessions |
| 777 | 14 | cosmopedia_v2 269, finemath 17, fineweb_edu 3, stack_edu 488 |  y_train, y_test = train_test_split( |
| 777 | 24 | finemath 777 | newcommand{\vecs}[1]{\overset { \scriptstyle \rightharpoonup} {\mathbf{#1}} |
| 777 | 26 | finemath 777 | newcommand{\vecd}[1]{\overset{-\!-\!\rightharpoonup}{\vphantom{a}\smash |
| 776 | 13 | finemath 3, fineweb_edu 9, stack_edu 764 | , TORT OR OTHERWISE, ARISING FROM, |
| 776 | 13 | cosmopedia_v2 268, finemath 17, fineweb_edu 3, stack_edu 488 | , y_train, y_test = train_test_ |
| 776 | 13 | finemath 776 |  \rightharpoonup} {\mathbf{#1}} }$$ |
| 776 | 17 | finemath 776 | ightharpoonup}{\vphantom{a}\smash {#1}}}$$ |
| 773 | 14 | cosmopedia_v2 267, finemath 17, fineweb_edu 3, stack_edu 486 | _test, y_train, y_test = train_test |

### 1,000+ documents (287 passages, top 200 shown)

| Docs | Tokens | Sources | Text |
|---|---|---|---|
| 4,772 | 16 | finemath 1, openstax 4771 |  OpenStax book is available for free at http://cnx.org/content/col |
| 4,771 | 14 | openstax 4771 | ⏎This OpenStax book is available for free at http://cnx.org |
| 4,766 | 13 | cosmopedia_v2 907, finemath 2414, fineweb_edu 336, openstax 52, stack_edu 1034, wikipedia 23 | 1, 2, 3, 4, 5 |
| 4,151 | 30 | finemath 4151 |  you for using the timer - this advanced tool can estimate your performance and suggest more practice questions. We have subscribed you to Daily Prep Questions via email. |
| 4,151 | 13 | finemath 4151 |  will pick new questions that match your level based on your Timer History |
| 4,151 | 15 | finemath 4151 |  week, we’ll send you an estimated GMAT score based on your performance |
| 4,141 | 31 | finemath 4141 | . We have subscribed you to Daily Prep Questions via email.⏎⏎Customized⏎for You⏎⏎we will pick new questions that match your level based on your Timer |
| 4,141 | 14 | finemath 4141 |  pick new questions that match your level based on your Timer History⏎⏎Track |
| 4,141 | 14 | finemath 4141 | ⏎⏎every week, we’ll send you an estimated GMAT score based |
| 4,141 | 28 | finemath 4141 | ’ll send you an estimated GMAT score based on your performance⏎⏎Practice⏎Pays⏎⏎we will pick new questions that match your level based on |
| 4,002 | 13 | fineweb_edu 1, wikipedia 4001 |  Province, Iran. At the 2006 census, |
| 4,002 | 13 | fineweb_edu 1, wikipedia 4001 |  At the 2006 census, its population was  |
| 3,999 | 13 | fineweb_edu 1, wikipedia 3998 | . At the 2006 census, its population was |
| 3,997 | 13 | fineweb_edu 1, wikipedia 3996 | , Iran. At the 2006 census, its |
| 3,995 | 13 | fineweb_edu 1, wikipedia 3994 |  Iran. At the 2006 census, its population |
| 3,877 | 24 | finemath 3877 |  questions that match your level based on your Timer History⏎⏎Track⏎⏎every week, we’ll send you an estimated GMAT |
| 3,805 | 18 | finemath 3804, fineweb_edu 1 | This is the end of the preview. Sign up to access the rest of the document. |
| 3,712 | 13 | finemath 3712 |  preview. Sign up to access the rest of the document.⏎⏎ |
| 3,605 | 13 | finemath 3605 |  Thank you for using the timer - this advanced tool can estimate your |
| 3,595 | 20 | finemath 3595 | ⏎⏎### GMAT Club Daily Prep⏎⏎#### Thank you for using the timer - this advanced tool can estimate |
| 3,333 | 13 | finemath 3333 |  new questions that match your level based on your Timer History⏎⏎# |
| 3,317 | 13 | finemath 3316, fineweb_edu 1 | ⏎This is the end of the preview. Sign up to access |
| 3,255 | 13 | cosmopedia_v2 252, finemath 2031, fineweb_edu 249, openstax 49, stack_edu 654, wikipedia 20 | , 2, 3, 4, 5, |
| 3,207 | 13 | cosmopedia_v2 11, finemath 2933, fineweb_edu 191, openstax 20, stack_edu 50, wikipedia 2 |  2 3 4 5 6 7  |
| 3,189 | 13 | cosmopedia_v2 11, finemath 2917, fineweb_edu 191, openstax 20, stack_edu 48, wikipedia 2 | 2 3 4 5 6 7 8 |
| 3,187 | 13 | cosmopedia_v2 210, finemath 2016, fineweb_edu 248, openstax 43, stack_edu 645, wikipedia 25 |  2, 3, 4, 5,  |
| 3,170 | 14 | finemath 2, stack_edu 3168 | .apache.org/licenses/LICENSE-2.0 |
| 3,169 | 13 | finemath 2, stack_edu 3167 | www.apache.org/licenses/LICENSE-2 |
| 3,168 | 13 | finemath 2, stack_edu 3166 | ://www.apache.org/licenses/LICENSE- |
| 3,139 | 13 | cosmopedia_v2 229, finemath 1948, fineweb_edu 241, openstax 44, stack_edu 653, wikipedia 24 | 2, 3, 4, 5, 6 |
| 3,061 | 13 | cosmopedia_v2 11, finemath 2816, fineweb_edu 171, openstax 20, stack_edu 41, wikipedia 2 |  3 4 5 6 7 8  |
| 3,033 | 13 | cosmopedia_v2 11, finemath 2785, fineweb_edu 171, openstax 23, stack_edu 41, wikipedia 2 | 3 4 5 6 7 8 9 |
| 3,029 | 14 | finemath 2987, fineweb_edu 42 |  preview has intentionally blurred sections. Sign up to view the full version. |
| 3,027 | 13 | finemath 2986, fineweb_edu 41 | This preview has intentionally blurred sections. Sign up to view the full |
| 2,986 | 13 | finemath 2986 | ⏎⏎This preview has intentionally blurred sections. Sign up to view the |
| 2,984 | 13 | finemath 2984 |  intentionally blurred sections. Sign up to view the full version.⏎⏎ |
| 2,939 | 13 | cosmopedia_v2 149, finemath 2081, fineweb_edu 313, openstax 39, stack_edu 338, wikipedia 19 |  1, 2, 3, 4,  |
| 2,891 | 13 | finemath 1, stack_edu 2890 |  the Apache License, Version 2.0 (the "License |
| 2,885 | 13 | finemath 1, stack_edu 2884 |  under the Apache License, Version 2.0 (the " |
| 2,875 | 13 | finemath 1, stack_edu 2874 |  http://www.apache.org/licenses/LICENSE |
| 2,858 | 15 | finemath 2858 |  blurred sections. Sign up to view the full version.⏎⏎View Full Document |
| 2,845 | 13 | finemath 1, fineweb_edu 2, stack_edu 2842 |  OR CONDITIONS OF ANY KIND, either express or implied. |
| 2,840 | 13 | finemath 2840 |  Sign up to view the full version.⏎⏎View Full Document⏎ |
| 2,838 | 13 | finemath 1, fineweb_edu 2, stack_edu 2835 |  WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied |
| 2,835 | 13 | finemath 1, stack_edu 2834 |  the License is distributed on an "AS IS" BASIS, |
| 2,834 | 13 | finemath 1, stack_edu 2833 |  Apache License, Version 2.0 (the "License"); |
| 2,824 | 13 | finemath 1, stack_edu 2823 |  under the License is distributed on an "AS IS" BASIS |
| 2,733 | 13 | finemath 2606, fineweb_edu 127 | 1. The problem statement, all variables and given/known data |
| 2,681 | 13 | cosmopedia_v2 2, finemath 2500, fineweb_edu 131, openstax 23, stack_edu 23, wikipedia 2 |  4 5 6 7 8 9  |
| 2,657 | 13 | finemath 13, fineweb_edu 14, openstax 2630 | ⏎By the end of this section, you will be able to |
| 2,655 | 16 | finemath 2655 | ⏎⏎# Events & Promotions⏎⏎###### Events & Promotions in June⏎Open Detailed Calendar |
| 2,654 | 13 | finemath 2654 |  Promotions⏎⏎###### Events & Promotions in June⏎Open Detailed Calendar⏎⏎ |
| 2,646 | 22 | finemath 2646 |  questions that match your level based on your Timer History⏎⏎# Events & Promotions⏎⏎###### Events & Promotions in June |
| 2,639 | 13 | finemath 1, stack_edu 2638 |  Licensed under the Apache License, Version 2.0 (the |
| 2,624 | 13 | finemath 2624 | ⏎⏎###### Events & Promotions in June⏎Open Detailed Calendar⏎⏎# |
| 2,622 | 13 | finemath 1, stack_edu 2621 |  may not use this file except in compliance with the License.⏎ |
| 2,610 | 13 | finemath 1, fineweb_edu 1, stack_edu 2608 |  CONDITIONS OF ANY KIND, either express or implied.⏎ |
| 2,601 | 13 | finemath 151, fineweb_edu 34, openstax 2416 | By the end of this section, you will be able to: |
| 2,601 | 13 | finemath 17, fineweb_edu 2, openstax 2582 |  for free at http://cnx.org/content/col1 |
| 2,595 | 13 | finemath 1, stack_edu 2594 |  License is distributed on an "AS IS" BASIS,⏎ |
| 2,588 | 13 | finemath 1, stack_edu 2587 |  distributed under the License is distributed on an "AS IS" BAS |
| 2,578 | 13 | finemath 1, stack_edu 2577 |  License, Version 2.0 (the "License");⏎ |
| 2,543 | 13 | finemath 1, stack_edu 2542 |  Unless required by applicable law or agreed to in writing, software⏎ |
| 2,497 | 13 | finemath 1, fineweb_edu 2, stack_edu 2494 |  WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or |
| 2,488 | 13 | finemath 1, stack_edu 2487 | ache.org/licenses/LICENSE-2.0⏎ |
| 2,466 | 13 | finemath 18, fineweb_edu 32, openstax 2416 |  the end of this section, you will be able to:⏎ |
| 2,440 | 13 | finemath 1, stack_edu 2439 |  you may not use this file except in compliance with the License. |
| 2,429 | 13 | finemath 2429 | ⏎⏎1. The problem statement, all variables and given/known |
| 2,415 | 13 | stack_edu 2415 |  required by applicable law or agreed to in writing, software⏎# |
| 2,407 | 13 | stack_edu 2407 | .org/licenses/LICENSE-2.0⏎# |
| 2,289 | 13 | cosmopedia_v2 152, finemath 1402, fineweb_edu 191, openstax 32, stack_edu 490, wikipedia 22 | , 3, 4, 5, 6, |
| 2,289 | 13 | cosmopedia_v2 1474, finemath 39, fineweb_edu 3, stack_edu 773 | ⏎import numpy as np⏎import matplotlib.pyplot as plt⏎ |
| 2,289 | 14 | stack_edu 2289 | org/licenses/LICENSE-2.0⏎#⏎# |
| 2,272 | 13 | stack_edu 2272 |  not use this file except in compliance with the License.⏎# |
| 2,262 | 13 | cosmopedia_v2 150, finemath 1374, fineweb_edu 194, openstax 30, stack_edu 488, wikipedia 26 |  3, 4, 5, 6,  |
| 2,251 | 13 | stack_edu 2251 | DITIONS OF ANY KIND, either express or implied.⏎# |
| 2,249 | 13 | stack_edu 2249 |  is distributed on an "AS IS" BASIS,⏎# |
| 2,226 | 13 | stack_edu 2226 | , Version 2.0 (the "License");⏎# |
| 2,204 | 13 | stack_edu 2204 | # Licensed under the Apache License, Version 2.0 ( |
| 2,181 | 13 | stack_edu 2181 | # Unless required by applicable law or agreed to in writing, software |
| 2,132 | 15 | finemath 2132 |  Hints (Greetings from The On-Line Encyclopedia of Integer Sequences!) |
| 2,132 | 22 | finemath 2132 | ⏎⏎Lookup \| Welcome \| Wiki \| Register \| Music \| Plot 2 \| Demos \| Index \| Browse \| |
| 2,132 | 14 | finemath 2132 |  \| WebCam⏎Contribute new seq. or comment \| Format \| |
| 2,131 | 14 | finemath 2131 | Greetings from The On-Line Encyclopedia of Integer Sequences!)⏎ A |
| 2,126 | 25 | finemath 2126 |  \| Plot 2 \| Demos \| Index \| Browse \| More \| WebCam⏎Contribute new seq. or comment \| |
| 2,125 | 13 | stack_edu 2125 | # distributed under the License is distributed on an "AS IS" |
| 2,120 | 13 | stack_edu 2120 |  You may obtain a copy of the License at⏎#⏎# |
| 2,114 | 13 | stack_edu 2114 | ⏎# Unless required by applicable law or agreed to in writing, |
| 2,113 | 14 | stack_edu 2113 |  by applicable law or agreed to in writing, software⏎# distributed under |
| 2,110 | 13 | stack_edu 2110 |  law or agreed to in writing, software⏎# distributed under the |
| 2,109 | 17 | stack_edu 2109 |  or agreed to in writing, software⏎# distributed under the License is distributed on an |
| 2,102 | 13 | finemath 2102 | ⏎The OEIS Community \| Maintained by The OEIS Foundation Inc. |
| 2,101 | 13 | stack_edu 2101 | ⏎# distributed under the License is distributed on an "AS IS |
| 2,098 | 22 | finemath 2098 | Cam⏎Contribute new seq. or comment \| Format \| Style Sheet \| Transforms \| Superseeker \| |
| 2,098 | 14 | stack_edu 2098 | , software⏎# distributed under the License is distributed on an "AS |
| 2,072 | 13 | stack_edu 2072 | # WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express |
| 2,061 | 22 | finemath 2061 | . Sign up to view the full document.⏎⏎View Full Document⏎Ask a homework question - tutors are online |
| 2,050 | 13 | stack_edu 2050 | ⏎# Licensed under the Apache License, Version 2.0 |
| 2,050 | 13 | stack_edu 2050 | # you may not use this file except in compliance with the License |
| 2,047 | 13 | stack_edu 2047 | ⏎# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either |
| 2,031 | 15 | stack_edu 2031 |  BASIS,⏎# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, |
| 2,031 | 14 | stack_edu 2031 |  License for the specific language governing permissions and⏎# limitations under the License |
| 2,029 | 14 | stack_edu 2029 |  See the License for the specific language governing permissions and⏎# limitations under |
| 2,029 | 13 | stack_edu 2029 |  the specific language governing permissions and⏎# limitations under the License. |
| 2,027 | 13 | stack_edu 2027 | ⏎# you may not use this file except in compliance with the |
| 2,023 | 14 | stack_edu 2023 |  implied.⏎# See the License for the specific language governing permissions and |
| 2,022 | 13 | cosmopedia_v2 152, finemath 1181, fineweb_edu 180, openstax 29, stack_edu 461, wikipedia 19 | 3, 4, 5, 6, 7 |
| 2,020 | 13 | finemath 1, stack_edu 2019 | /bin/env python⏎# -*- coding: utf-8 |
| 2,020 | 13 | stack_edu 2020 | " BASIS,⏎# WITHOUT WARRANTIES OR CONDITIONS OF |
| 2,019 | 14 | stack_edu 2019 | ⏎# See the License for the specific language governing permissions and⏎# |
| 2,018 | 17 | stack_edu 2018 |  except in compliance with the License.⏎# You may obtain a copy of the License |
| 2,017 | 13 | stack_edu 2017 |  use this file except in compliance with the License.⏎# You |
| 2,016 | 13 | finemath 2016 | The OEIS Community \| Maintained by The OEIS Foundation Inc.⏎⏎ |
| 2,016 | 13 | finemath 18, openstax 1998 |  end of this section, you will be able to:⏎• |
| 2,016 | 13 | stack_edu 2016 |  this file except in compliance with the License.⏎# You may |
| 2,015 | 13 | finemath 1, stack_edu 2014 | usr/bin/env python⏎# -*- coding: utf- |
| 2,015 | 13 | stack_edu 2015 |  file except in compliance with the License.⏎# You may obtain |
| 2,013 | 13 | finemath 1, stack_edu 2012 | bin/env python⏎# -*- coding: utf-8 -*- |
| 2,012 | 13 | stack_edu 2012 |  License.⏎# You may obtain a copy of the License at |
| 2,011 | 14 | finemath 2011 |  OEIS Community \| Maintained by The OEIS Foundation Inc.⏎⏎Last modified |
| 2,011 | 14 | stack_edu 2011 | ⏎#⏎# Unless required by applicable law or agreed to in writing |
| 2,006 | 18 | stack_edu 2006 |  distributed on an "AS IS" BASIS,⏎# WITHOUT WARRANTIES OR CONDITIONS |
| 2,000 | 13 | stack_edu 2000 | ⏎⏎⏎if __name__ == '__main__':⏎    main() |
| 2,000 | 13 | stack_edu 2000 | ITIONS OF ANY KIND, either express or implied.⏎# See |
| 1,999 | 19 | stack_edu 1999 |  OF ANY KIND, either express or implied.⏎# See the License for the specific language governing |
| 1,997 | 13 | finemath 1997 | ⏎⏎ Hints (Greetings from The On-Line Encyclopedia of |
| 1,994 | 13 | finemath 9, fineweb_edu 2, openstax 1983 |  free at http://cnx.org/content/col11 |
| 1,994 | 14 | stack_edu 1994 | License");⏎# you may not use this file except in compliance with |
| 1,993 | 15 | stack_edu 1993 |  (the "License");⏎# you may not use this file except in |
| 1,992 | 17 | stack_edu 1992 |  Version 2.0 (the "License");⏎# you may not use this |
| 1,987 | 13 | stack_edu 1987 | licenses/LICENSE-2.0⏎#⏎# Unless |
| 1,987 | 18 | stack_edu 1987 | LICENSE-2.0⏎#⏎# Unless required by applicable law or agreed to |
| 1,986 | 13 | stack_edu 1986 | /LICENSE-2.0⏎#⏎# Unless required |
| 1,984 | 17 | finemath 1984 | ; graph; refs; listen; history; text; internal format)⏎ OFFSET |
| 1,979 | 13 | finemath 1979 |  listen; history; text; internal format)⏎ OFFSET  |
| 1,947 | 15 | finemath 1947 |  STATUS approved⏎⏎Lookup \| Welcome \| Wiki \| Register \| Music \| Plot |
| 1,898 | 13 | stack_edu 1898 | ⏎# You may obtain a copy of the License at⏎# |
| 1,896 | 13 | finemath 1, stack_edu 1895 | #!/usr/bin/env python⏎# -*- coding: utf |
| 1,895 | 13 | cosmopedia_v2 102, stack_edu 1793 | if __name__ == '__main__':⏎    unittest.main |
| 1,893 | 13 | stack_edu 1893 | .⏎# You may obtain a copy of the License at⏎ |
| 1,876 | 13 | openstax 1876 |  of this section, you will be able to:⏎•⏎ |
| 1,836 | 13 | stack_edu 1836 | #⏎# Licensed under the Apache License, Version 2. |
| 1,833 | 13 | stack_edu 1833 | ⏎#⏎# Licensed under the Apache License, Version 2 |
| 1,826 | 13 | cosmopedia_v2 137, finemath 1090, fineweb_edu 175, openstax 28, stack_edu 377, wikipedia 19 |  4, 5, 6, 7,  |
| 1,825 | 13 | cosmopedia_v2 100, stack_edu 1725 |  __name__ == '__main__':⏎    unittest.main() |
| 1,822 | 13 | stack_edu 1822 | # You may obtain a copy of the License at⏎#⏎ |
| 1,819 | 13 | cosmopedia_v2 304, finemath 8, fineweb_edu 1058, openstax 24, wikipedia 425 |  1960s and 1970s |
| 1,805 | 13 | finemath 1805 |  up to view the full version.⏎⏎View Full Document⏎This |
| 1,801 | 13 | finemath 1801 |  to view the full version.⏎⏎View Full Document⏎This is |
| 1,799 | 13 | finemath 1799 |  view the full version.⏎⏎View Full Document⏎This is the |
| 1,798 | 20 | finemath 1798 |  the full version.⏎⏎View Full Document⏎This is the end of the preview. Sign up to |
| 1,795 | 13 | cosmopedia_v2 2, finemath 1632, fineweb_edu 124, openstax 23, stack_edu 12, wikipedia 2 | 4 5 6 7 8 9 1 |
| 1,787 | 13 | cosmopedia_v2 143, finemath 1049, fineweb_edu 178, openstax 28, stack_edu 375, wikipedia 14 | 4, 5, 6, 7, 8 |
| 1,783 | 13 | finemath 1782, wikipedia 1 |  number of positive integers not greater than n that are coprime to n |
| 1,782 | 24 | finemath 1782 | 1 Returns the parity of Ω(n), such that λ(n) = (-1)Ω(n) μ |
| 1,782 | 50 | finemath 1782 |  Returns: 1, if n has an even number of prime factors (and is square free) −1, if n has an odd number of prime factors (and is square free) 0, if n has a squared prime factor Λ |
| 1,782 | 34 | finemath 1782 |  Returns log(p) if n is a power pk of any prime p (for any k >= 1), else returns 0⏎⏎The prime factorization of  |
| 1,782 | 23 | finemath 1782 |  Returns the sum of divisors (σ(n)) divided by the total number of divisors (τ(n)) G |
| 1,782 | 25 | finemath 1782 |  Returns the total number of divisors (τ(n)) divided by the sum of the reciprocal of each divisors⏎⏎The number  |
| 1,782 | 18 | finemath 1782 | )⏎⏎1 φ(n) n⏎Euler Totient Carmichael Lambda Prime Pi φ |
| 1,782 | 13 | finemath 1782 |  Total number of positive integers not greater than n that are coprime to |
| 1,782 | 13 | finemath 1782 |  of positive integers not greater than n that are coprime to n λ |
| 1,782 | 26 | finemath 1782 |  Smallest positive number such that aλ(n) ≡ 1 (mod n) for all a coprime to n π |
| 1,782 | 19 | finemath 1782 |  The number of ways n can be represented as the sum of 2 squares⏎⏎There are  |
| 1,776 | 14 | finemath 1776 |  (list; graph; refs; listen; history; text; internal |
| 1,764 | 13 | stack_edu 1764 | ⏎⏎⏎if __name__ == "__main__":⏎    main() |
| 1,763 | 13 | finemath 1763 | .⏎⏎ Hints (Greetings from The On-Line Encyclopedia |
| 1,748 | 15 | finemath 1748 | ⏎⏎Filter by: Content type:⏎Stage:⏎Challenge level:⏎⏎ |
| 1,744 | 17 | finemath 1744 | . Sign up to access the rest of the document.⏎⏎Unformatted text preview: |
| 1,736 | 13 | cosmopedia_v2 138, finemath 998, fineweb_edu 171, openstax 29, stack_edu 381, wikipedia 19 | , 4, 5, 6, 7, |
| 1,734 | 13 | finemath 1, stack_edu 1733 | #!/usr/bin/env python3⏎# -*- coding: |
| 1,698 | 13 | finemath 1, stack_edu 1697 | usr/bin/env python3⏎# -*- coding: utf |
| 1,693 | 13 | finemath 1, stack_edu 1692 | bin/env python3⏎# -*- coding: utf-8 |
| 1,688 | 13 | finemath 1, stack_edu 1687 | /bin/env python3⏎# -*- coding: utf- |
| 1,682 | 13 | finemath 1, stack_edu 1681 | /env python3⏎# -*- coding: utf-8 -*- |
| 1,674 | 13 | cosmopedia_v2 12, finemath 1371, fineweb_edu 202, openstax 19, stack_edu 67, wikipedia 3 | 1 2 3 4 5 6 7 |
| 1,664 | 13 | finemath 1664 |  Foundation.⏎⏎ Hints (Greetings from The On-Line |
| 1,645 | 13 | finemath 1645 | :⏎⏎Filter by: Content type:⏎Stage:⏎Challenge |
| 1,636 | 13 | cosmopedia_v2 274, finemath 6, fineweb_edu 960, openstax 23, wikipedia 373 |  the 1960s and 1970 |
| 1,624 | 13 | finemath 1624 |  number⏎Distinct Factors Total Factors Radical ω(n)  |
| 1,624 | 15 | finemath 1624 | (n) = (-1)Ω(n) μ(n) |
| 1,624 | 16 | finemath 1624 |  0, if n has a squared prime factor Λ(n)  |
| 1,624 | 15 | finemath 1624 | ⏎Total Divisors Sum of Divisors Aliquot Sum τ(n)  |
| 1,624 | 13 | finemath 1624 |  Total number of the positive divisors of n σ(n)  |
| 1,624 | 13 | finemath 1624 |  Sum of all the positive divisors of n s(n)  |
| 1,624 | 13 | finemath 1624 |  Sum of the proper positive divisors of n A(n)  |
| 1,624 | 16 | finemath 1624 |  by the total number of divisors (τ(n)) G(n)  |
| 1,624 | 15 | finemath 1624 |  Returns the nth root of the product of n divisors H(n)  |
| 1,624 | 16 | finemath 1624 | ) n⏎Euler Totient Carmichael Lambda Prime Pi φ(n)  |
| 1,624 | 16 | finemath 1624 |  positive integers not greater than n that are coprime to n λ(n)  |
| 1,624 | 17 | finemath 1624 | 1 (mod n) for all a coprime to n π(n) ≈  |
| 1,624 | 16 | finemath 1624 |  Total number of primes less than or equal to n r2(n)  |
| 1,624 | 17 | finemath 1624 | ⏎⏎ m n mod m 2 3 4 5 6 7 |
| 1,593 | 13 | finemath 1593 | ⏎⏎### Triangular Pyramid⏎⏎Length = n⏎ Surface area  |
| 1,567 | 13 | cosmopedia_v2 1, stack_edu 1566 | # -*- coding: utf-8 -*-⏎"""⏎Created on |
| 1,563 | 14 | finemath 1563 |  0 Returns log(p) if n is a power pk |
| 1,542 | 13 | cosmopedia_v2 193, finemath 18, fineweb_edu 963, openstax 23, wikipedia 345 |  1950s and 1960s |
| 1,542 | 13 | cosmopedia_v2 987, finemath 3, fineweb_edu 459, openstax 2, wikipedia 91 |  the late 19th and early 20th centuries |
| 1,524 | 13 | finemath 1524 | Similar topics Replies Last post⏎Similar⏎Topics:⏎ |
| 1,496 | 13 | cosmopedia_v2 148, finemath 4, fineweb_edu 898, openstax 24, wikipedia 422 |  1970s and 1980s |

## Most repetitive documents

| Value | Source | Tokens | Start | Snippet |
|---|---|---|---|---|
| 0.9728 | finemath | 49,380 | 1,486,045,128 | # 验证LeetCode Surrounded Regions 包围区域的DFS方法⏎⏎class Solution {⏎public:⏎void solve(vector<vector<char> >& board) {⏎for (int i = 0; i < board.size(); ++i) {⏎for (in |
| 0.9334 | stack_edu | 10,169 | 1,836,631,655 | def Limpar(self):⏎    self.Acre.setStyleSheet("QPushButton {\n"⏎"    color: #333;\n"⏎"    border: 2px solid #555;\n"⏎"    border-radius: 15px;\n"⏎"    border-st |
| 0.9192 | finemath | 5,456 | 1,610,030,783 | # Common Core: 6th Grade Math : Understand Independent and Dependent Variables: CCSS.Math.Content.6.EE.C.9⏎⏎## Example Questions⏎⏎### Example Question #1 : Unde |
| 0.9096 | stack_edu | 23,753 | 1,841,165,910 | import numpy as np⏎from distance3d.gjk._gjk_original import (⏎    SimplexInfo, Solution, BarycentricCoordinates,⏎    distance_subalgorithm_with_backup_procedure |
| 0.9083 | stack_edu | 19,051 | 1,921,529,099 | import heterocl as hcl⏎from computeGraphs.CustomGraphFunctions import *⏎⏎################## 4D SPATIAL DERIVATIVE FUNCTION #################⏎⏎# Calculate deriva |
| 0.9053 | stack_edu | 32,762 | 1,894,848,549 | import unittest⏎import dolphindb as ddb⏎from pandas.testing import assert_frame_equal⏎from setup import HOST, PORT⏎⏎⏎class DBInfo:⏎    dfsDBName = 'dfs:/ |
| 0.8982 | stack_edu | 18,486 | 1,929,437,962 | import openpyxl⏎import xlrd⏎import MySQLdb⏎import mysql.connector⏎⏎def xwres_excel_to_mysql():⏎⏎    # Open the workbook and define the worksheet⏎    exc |
| 0.8945 | finemath | 8,346 | 1,607,941,756 | # sustainable Models⏎⏎These models and simulations have been tagged “sustainable”.⏎⏎The simulation integrates or sums (INTEG) the Nj population, with a change o |
| 0.8891 | finemath | 10,323 | 1,681,513,612 | The Yoneda Lemma⏎There are two distinct theorems called “the Yoneda Lemma”⏎Statement (Theorem 1)⏎Let $% shorthands \newcommand{\cl}[1]{ \mathcal{#1} } \newcomma |
| 0.8868 | finemath | 11,871 | 1,718,221,084 | Cody⏎⏎# Problem 434. Return the Fibonacci Sequence⏎⏎Solution 2786614⏎⏎Submitted on 5 Aug 2020 by Natsuki Yokoyama⏎This solution is locked. To view this solution |
| 0.8857 | stack_edu | 3,372 | 1,838,446,020 | from collections import defaultdict⏎⏎h1 = intern('H1')⏎h2 = intern('H2')⏎h3 = intern('H3')⏎h4 = intern('H4')⏎⏎c = lambda: None⏎⏎h1_d = defaultdict(c,⏎           |
| 0.8791 | finemath | 2,658 | 1,434,994,025 | # let v and a be the instantaneous velocity and acceleration of a particle moving in a circle. Then rate of change of speed dv/dt of the particle is equal to :⏎ |
| 0.8764 | cosmopedia_v2 | 2,560 | 1,227,587,420 | **Unit: Resistors in Series**⏎⏎In electric circuits, multiple resistors can be connected in various ways to control the flow of electrical current. Two common c |
| 0.871 | finemath | 2,144 | 1,536,566,864 | # Finding Slope – Intercept From an Equation STEPS : 1. Equation must be in y = mx + b form 2. The slope is the coefficient of “x” ( m ) 3. The y - intercept.⏎⏎ |
| 0.8653 | finemath | 5,824 | 1,515,420,006 | 5 added 120 characters in body⏎⏎A Munchausen Number in base $$\b\$$, also known as a Perfect digit-to-digit invariant or PDDI is a peculiar type of positive int |
| 0.8629 | stack_edu | 52,960 | 1,810,600,589 | #!/usr/bin/env python3⏎##############################################################################⏎# Project:  arrayfunc⏎# Module:   test_fmod.py⏎# Purpose:  |
| 0.8612 | finemath | 8,705 | 1,593,015,666 | Cody⏎⏎# Problem 434. Return the Fibonacci Sequence⏎⏎Solution 510921⏎⏎Submitted on 9 Oct 2014 by Georges⏎This solution is locked. To view this solution, you need |
| 0.8592 | cosmopedia_v2 | 1,858 | 1,191,784,388 | Course Unit: Visualizing Fractions Using Models and Diagrams⏎⏎Welcome to our journey into the world of fractions! Today, we're going to explore how models and d |
| 0.8548 | finemath | 7,131 | 1,522,663,475 | Support (Topology)⏎Definition⏎For some topological space $%% general %% % shorthands \newcommand{\cl}[1]{ \mathcal{#1} } \newcommand{\sc}[1]{ \mathscr{#1} } \ne |
| 0.8482 | finemath | 3,925 | 1,574,687,843 | Presentation is loading. Please wait.⏎⏎# 6.1 – Graphing Systems of Equations⏎⏎## Presentation on theme: "6.1 – Graphing Systems of Equations"— Presentation tran |
| 0.8427 | finemath | 47,445 | 1,739,075,588 | # The Syracuse Conjecture (the Syracuse sequence for the numbers 1 to 200)⏎⏎## www.lactamme.polytechnique.fr⏎⏎#### CMAP (Centre de Mathématiques APpliquées) UMR |
| 0.8424 | stack_edu | 564 | 1,796,838,872 | def nats(n):⏎  yield n⏎  yield from nats(n+1)⏎⏎def sieve(s):⏎  n = next(s)⏎  yield n⏎  yield from sieve(i for i in s if i%n != 0)⏎⏎p = sieve(nats(10000000000 |
| 0.8392 | stack_edu | 10,096 | 1,834,629,948 | """This module contains the tests for the CyhyNotificationMessage class."""⏎⏎import unittest⏎⏎from cyhy.mailer.CyhyNotificationMessage import CyhyNotificationMe |
| 0.8384 | finemath | 3,539 | 1,493,385,159 | is below this banner.⏎⏎Can't find a solution anywhere?⏎⏎NEED A FAST ANSWER TO ANY QUESTION OR ASSIGNMENT?⏎⏎You will get a detailed answer to your question or as |
| 0.8381 | finemath | 2,649 | 1,588,134,518 | ﻿ Software for Games & Entertainment⏎⏎Categories⏎⏎Math Mania 4.9⏎⏎The goal of this game is to get the tile with the number 2048. In each round there is a tile w |
| 0.8296 | finemath | 4,209 | 1,449,906,654 | Problem Set - Graphing Rational Functions⏎⏎## Problem Set - Graphing Rational Functions⏎⏎ Let $f\left(x\right)=y$ where ${x}^{2}+{y}^{2}=1$. Graph $f\left(x\rig |
| 0.8295 | stack_edu | 16,993 | 1,969,528,055 | # -*- coding: utf-8 -*-⏎# Copyright (c) 2015 Brad Newbold (wudan07 [at] gmail.com)⏎# See LICENSE for details.⏎# glyph.py⏎#⏎"""wIcon library:⏎	glyph provides Gly |
| 0.8284 | finemath | 2,191 | 1,693,034,776 | # Common Core: High School - Functions : Symmetry and Periodicity of Trigonometric Functions: CCSS.Math.Content.HSF.TF.B.4⏎⏎## Example Questions⏎⏎← Previous 1⏎⏎ |
| 0.8263 | stack_edu | 8,504 | 1,790,395,745 | """⏎This file is part of famafrench.⏎Copyright (c) 2020, Christian Jauregui <<\|email\|>>⏎See file LICENSE.txt for license information.⏎⏎Filename⏎________⏎`exam |
| 0.824 | stack_edu | 9,688 | 1,830,716,821 | import numpy⏎import pandas as pd⏎from keras.models import Sequential⏎from keras.layers import Dense⏎from keras.wrappers.scikit_learn import KerasClassifier⏎from |
| 0.8236 | finemath | 6,107 | 1,541,025,979 | # 5.3 – Solving Multi-Step Inequalities. *Just like solving equations*⏎⏎## Presentation on theme: "5.3 – Solving Multi-Step Inequalities. *Just like solving equ |
| 0.8218 | stack_edu | 7,409 | 1,871,091,969 | import io⏎import time⏎import os⏎from PIL import Image⏎from AirSimClient import *⏎os.chdir('..\..')⏎print('Working from directory: ', os.getcwd())⏎gpsCoor |
| 0.8213 | finemath | 5,340 | 1,619,062,799 | 3 added 33 characters in body edited Mar 29 '14 at 17:27 queenbee 49833 silver badges77 bronze badges To elaborate on Greg Snow's answer: suppose your data is i |
| 0.8206 | stack_edu | 78,480 | 1,944,130,440 | """Unit tests for the 1D Riemann solvers.⏎"""⏎⏎import pytest⏎import warnings⏎from pytest import approx⏎from numpy import array, interp, diff, sqrt, abs, argmin, |
| 0.8205 | finemath | 1,399 | 1,513,288,141 | # Trigonometry Examples⏎⏎Solve the Triangle A=60 degrees b=9 a=16⏎The law of sines is based on the proportionality of sides and angles in triangles. The law sta |
| 0.8187 | finemath | 7,907 | 1,528,360,213 | of 43 /43⏎4.1B – Probability Distribution MEAN of discrete random variable: µ = ΣxP(x) • EACH x is multiplied by its probability and the products are added. • µ |
| 0.8177 | finemath | 873 | 1,637,581,046 | Hands on Equations Instructions⏎⏎# Hands  On  Equations     Pawns   Blue  pawns:    Positive  x,      x   White  pawns:    Negative  x,      –  x       Circles  |
| 0.817 | finemath | 13,671 | 1,444,862,857 | # First course in probability solutions manual 8th edition⏎⏎### A First Course in Probability 9th Edition-жњєе™Ёе­¦⏎⏎A Solution Manual for A First Course In. 20 |
| 0.8164 | stack_edu | 4,739 | 1,764,451,484 | print('\nGrovers Algorithm')⏎print('------------------\n')⏎⏎from qiskit import QuantumRegister, ClassicalRegister, QuantumCircuit, execute,IBMQ⏎import math⏎⏎IBM |
| 0.8137 | stack_edu | 3,566 | 1,834,946,136 | # -*- coding: utf-8 -*-⏎"""'Mobile phones, devices' part of product categories dictionary.⏎⏎Must hold subcategories of 'Mobile phones, devices'⏎category in the  |
| 0.8089 | finemath | 1,697 | 1,665,670,823 | # Find the Upper and Lower Bounds f(x)=x^4+6x^3+7x^2-6x-8⏎⏎Find every combination of .⏎If a polynomial function has integer coefficients, then every rational ze |
| 0.8075 | stack_edu | 6,434 | 1,908,834,429 | """⏎This file is part of famafrench.⏎Copyright (c) 2020, Christian Jauregui <<\|email\|>>⏎See file LICENSE.txt for license information.⏎⏎Filename⏎_________⏎`exa |
| 0.8048 | finemath | 3,710 | 1,594,303,828 | 3 replaced http://mathematica.stackexchange.com/ with https://mathematica.stackexchange.com/ edited Apr 13 '17 at 12:55 Here is how you can apply the same princ |
| 0.8045 | finemath | 13,796 | 1,629,866,076 | Cody⏎⏎# Problem 713. Find the maximum number of decimal places in a set of numbers⏎⏎Solution 2565342⏎⏎Submitted on 16 Jun 2020 by Raúl Ibáñez Couoh⏎This solutio |
| 0.8032 | stack_edu | 17,424 | 1,879,897,061 | """⏎Extra tests for three level nesting with un/or.⏎"""⏎from test.utils import act_and_assert⏎⏎import pytest⏎⏎# pylint: disable=too-many-lines⏎⏎⏎@pytest.mark.gf |
| 0.8016 | finemath | 1,020 | 1,664,038,147 | # Solve the Triangle A=51 , b=14 , a=6⏎⏎, ,⏎The law of sines is based on the proportionality of sides and angles in triangles. The law states that for the angle |
| 0.7978 | finemath | 21,557 | 1,453,380,956 | of 79 /79⏎Deﬁnitions Main result Non-bijective proof Final remarks Descent sets of cyclic permutations Sergi Elizalde Dartmouth College AMS Fall Eastern Section |
| 0.7977 | finemath | 2,405 | 1,718,534,048 | # Common Core: High School - Algebra : Calculate Maximum or Minimum of Quadratic by Completing the Square: CCSS.Math.Content.HSA-SSE.B.3b⏎⏎## Example Questions⏎ |
| 0.7962 | finemath | 8,059 | 1,490,266,174 | Like this presentation? Why not share!⏎⏎# 3 2 linear equations and lines⏎⏎## by math123a on Jun 23, 2011⏎⏎• 864 views⏎⏎### Views⏎⏎Total Views⏎864⏎Views on Slide |
| 0.7959 | finemath | 1,423 | 1,536,947,303 | # Common Core: High School - Number and Quantity : Vector Magnitude and Direction: CCSS.Math.Content.HSN-VM.A.1⏎⏎## Example Questions⏎⏎### Example Question #1 : |

## Highest rare-character rate

| Value | Source | Tokens | Start | Snippet |
|---|---|---|---|---|
| 0.8604 | stack_edu | 1,039 | 1,794,308,515 | '''⏎Defines the set of symbols used in text input to the model.⏎'''⏎#from text import cmudict⏎⏎⏎_pad        = '_'⏎_eos        = '~'⏎_characters = 'ሀሁሂሃሄህሆለሉሊላ |
| 0.86 | finemath | 4,244 | 1,573,797,101 | If you're seeing this message, it means we're having trouble loading external resources on our website.⏎⏎If you're behind a web filter, please make sure that th |
| 0.8555 | fineweb_edu | 768 | 37,589,961 | ᓂᕐᔪᑏᑦ ᑎᑎᕋᐅᔭᖅᓯᒪᔪᑦ ᓂᕐᔪᑎᙳᐊᓂᒃ ᐅᓂ� |
| 0.8411 | wikipedia | 3,310 | 2,028,916,472 | Sumbat Davitis Dze (), or Sumbat, son of David, in modern English transliteration, was the 11th-century Georgian chronicler who described in his The Life and Ta |
| 0.7605 | fineweb_edu | 3,324 | 770,767,181 | ꯏꯁꯤꯡ ꯑꯁꯤ ꯃꯅꯨꯡ ꯃꯄꯥꯟ ꯐꯥꯎꯅꯥ ꯎꯕ ꯉꯝꯕ,ꯃ� |
| 0.76 | stack_edu | 225 | 1,805,212,379 | from sys import argv⏎# 실행하는 방법은 '실행 결과'를 참고하세요⏎스크립트, 첫번째 |
| 0.7471 | stack_edu | 696 | 1,920,016,283 | #-- if문⏎# ● 조건식을 평가하고 참인 경우만 구문이 수행⏎# ● 2개 이상의 구 |
| 0.7426 | stack_edu | 2,366 | 1,918,441,849 | dialog_how_list = {⏎	'창조': ["왜 그렇게 위키에 집착하는걸까, 안쓰러운 사람."],⏎ |
| 0.7372 | stack_edu | 548 | 1,864,431,028 | song = """빠빠라 빠빠라 빠 삐삐리 빠삐코, (헤이!)⏎더울수록 시원한 맛 삼강 |
| 0.7326 | cosmopedia_v2 | 546 | 1,306,019,061 | A couple of months ago, I came across an interesting request on Reddit's /r/translator community. A user who goes by u/RaMa_108 had posted a message written in  |
| 0.708 | stack_edu | 476 | 1,828,884,573 | class 부모(object):⏎⏎    def 덮어쓰기(self):⏎        print("부모 덮어쓰기()")⏎⏎    def 묵시적_동작(self):⏎        print("� |
| 0.7007 | stack_edu | 411 | 1,795,432,419 | #프로그래머 X는 입력값을 숫자를 입력하거나 문자를 입력하려고 하 |
| 0.6983 | stack_edu | 696 | 1,881,016,714 | class C1:⏎    def m(self): ⏎        return 'parent'⏎⏎class C2(C1): # 1. C2클래스는 C1클래스를 상속받고 있다.⏎    def m |
| 0.6965 | fineweb_edu | 3,951 | 880,504,449 | Paper is very useful. You can literally scribble something down and then an archaeologist 1000 years in the future can find this permanent record. Chess notatio |
| 0.6943 | fineweb_edu | 880 | 664,203,122 | I'm a bit of a DBA newbie here (coming from a programming background having to fill the role of a DBA), so please excuse by blantant and somewhat basic ignoranc |
| 0.691 | stack_edu | 851 | 1,893,587,375 | # https://www.acmicpc.net/problem/10178⏎⏎# 백준 알고리즘 10178번 할로윈의 사탕⏎⏎# 문제⏎# 할로 |
| 0.6845 | stack_edu | 786 | 1,882,753,838 | #!/usr/bin/env python⏎# coding: utf-8⏎⏎# # 6.2 오토인코더로 망가진 이미지 복원하기⏎# 잡음제거 |
| 0.6788 | stack_edu | 2,593 | 1,821,131,526 | #3) 다차원 배열의 계산⏎⏎⏎#######KEYWORD########⏎⏎⏎⏎⏎⏎######################⏎⏎#다차원 배열이란 숫자를 한줄(1차� |
| 0.6781 | stack_edu | 1,985 | 1,894,724,911 | import requests, sys, re⏎from concurrent.futures import ThreadPoolExecutor⏎ ⏎ ⏎def gas(no):⏎	s = requests.Session()⏎	url = "https://www.indihome.co.id/verifikas |
| 0.6777 | stack_edu | 332 | 1,890,562,003 | # 사용자에게 이름을 입력받고 변수에 저장⏎first_name = input('What is your first name? ')⏎# 사용자에� |
| 0.6772 | stack_edu | 158 | 1,945,346,008 | # 한 개만 출력 하기⏎print("안녕하세요")⏎# 여러 개 출력 하기⏎print("저의", "이름은 |
| 0.6667 | stack_edu | 642 | 1,818,216,052 | import matplotlib.pyplot as plt⏎import pandas as pd⏎⏎df_all = df[(df["시군구별"] == "전국") & (df["성별"] == "전체")] 	# 데이터 프레� |
| 0.6639 | stack_edu | 119 | 1,767,800,230 | #사용자의 입력을 애플리케이션으로 가져오기 ⏎in_str = input("입력해주세요 |
| 0.658 | fineweb_edu | 3,237 | 189,707,991 | Oxford Beginners Japanese Dictionary⏎A new easy-to-use japanese dictionary, specifically suited to adult beginner level, offering all the words and phrases you’ |
| 0.6578 | stack_edu | 976 | 1,875,378,073 | # 도전과제 # 1⏎# Azure Custom Vision 서비스를 생성하세요.⏎# 이미지를 분석하고 설명 |
| 0.6569 | stack_edu | 612 | 1,895,069,794 | # < 클래스 메소드 >⏎# 파이썬 에서는 클래스 멤버에 해당되는 메소드� |
| 0.651 | stack_edu | 2,298 | 1,854,814,756 | """⏎Solves the 1D advection equation with a Riemann Solver and the Finite Volume⏎Method using the PyClaw Package.⏎⏎    ∂q/∂t + u ∂q/∂x = 0⏎⏎q : The conserved qu |
| 0.649 | stack_edu | 772 | 1,896,069,464 | from socket import *⏎⏎serverSock = socket(AF_INET, SOCK_STREAM) # 객체 생성 => 소켓 생성⏎serverSock.bind(('', 8080)) # bind는 소켓을 만 |
| 0.6486 | stack_edu | 1,807 | 1,948,765,738 | # 데이터베이스 모델 만들기⏎# Base 클래스에서 SQLAlchemy 모델 생성⏎# SQLAlchemy 모델을 � |
| 0.6447 | fineweb_edu | 13,174 | 456,101,866 | December 28, 2011⏎AN ALTERNATIVE PERSPECTIVE FOR LEARNING⏎Environment is the best book, from which children learn most of the basic lessons of life. Environment |
| 0.6389 | stack_edu | 108 | 1,856,428,322 | # 글자를 greeting 변수에 보관한다⏎greeting = 'Hello Python from String!'⏎⏎# 이후 변수를 통해서 해당 글자들 |
| 0.6383 | stack_edu | 282 | 1,852,758,645 | # 연습에 도움이되는 도전 과제가 있습니다.⏎# 아래 코드를 수정할 수 � |
| 0.6351 | stack_edu | 3,886 | 1,924,056,951 | # coding: utf-8⏎⏎# ### Modified PAA model by Scott Lee, systrader79⏎# ⏎# 1. 전략의 컨셉⏎#  ⏎#  - 다중 모멘텀 기반의 multi asset dynamic asset allocation |
| 0.6329 | cosmopedia_v2 | 711 | 1,213,512,007 | One sunny day, two friends named Sakura from Japan and Kanya from Laos were playing together. They found a piece of paper blowing in the wind with writing on bo |
| 0.6323 | stack_edu | 2,377 | 1,922,471,293 | from rest_framework.views import APIView⏎from rest_framework.response import Response⏎from . import models⏎from . import serializers⏎⏎# Create your views here.⏎ |
| 0.6202 | stack_edu | 1,040 | 1,780,778,854 | """⏎Ref: http://kkma.snu.ac.kr/documents/?doc=postag⏎sign_dict : 토큰 추출 대상⏎stop_dict : 토크 추출 제외 대상⏎"""⏎⏎noun |
| 0.6103 | stack_edu | 739 | 1,801,968,567 | """⏎가로 길이가 2이고 세로의 길이가 1인 직사각형 모양의 타일이 있습니다 |
| 0.6101 | stack_edu | 159 | 1,865,711,909 | print('总有一天综艺一天会发现')⏎print('教师里的灯还亮着你没走')⏎pingt('燃烧我的卡路里')⏎print('佛系 |
| 0.6078 | stack_edu | 334 | 1,766,145,328 | print("영희에겐 꼬마 양이 있지.")⏎print("양털은 {}처럼 새하얗네.".format('눈'))⏎print("그리고 |
| 0.6075 | finemath | 1,330 | 1,514,999,999 | Integration by specific formulaes - Method 10⏎⏎Chapter 7 Class 12 Integrals⏎Concept wise⏎⏎Introducing your new favourite teacher - Teachoo Black, at only ₹83 pe |
| 0.6051 | finemath | 1,636 | 1,652,055,933 | PP-PS1&aring;&reg;Œ&aelig;•&acute;&egrave;&copy;&sup3;&egrave;&sect;&pound;&ccedil;‰ˆ-V2[1].0⏎⏎# Anone bone ctwo dthree emorethanthree c 2and4 6 |
| 0.6039 | stack_edu | 563 | 1,844,877,520 | """⏎Q. 괄호가 바르게 짝지어졌다는 것은⏎'(' 문자로 열렸으면 반드시 짝 |
| 0.6018 | fineweb_edu | 2,348 | 841,143,749 | Quechua Syllabics was invented by Nima Farid, and is a way to write Quechua languages with Canadian Aboriginal Syllabics. Not all Quechua languages or dialects  |
| 0.599 | stack_edu | 1,010 | 1,860,041,279 | # 3) 편향⏎#⏎########### KEYWORD ###############⏎# net값 : 가중치의 곱과 입력 값 그리고 편향의 총 합.⏎ |
| 0.5972 | stack_edu | 144 | 1,877,706,339 | from flask import Flask⏎app = Flask(__name__)  # 플라스크 인스턴스를 생성합니다.⏎⏎# /에 접근할 때 호출됩� |
| 0.5956 | stack_edu | 319 | 1,845,721,192 | from parasol import Tokenizer⏎⏎t1 = Tokenizer(decompose=True)⏎t2 = Tokenizer(decompose=False)⏎⏎texts = [⏎  "행운을 빌어요",⏎  "달이 기운 밤 퍼� |
| 0.5913 | finemath | 1,189 | 1,510,867,026 | If you're seeing this message, it means we're having trouble loading external resources on our website.⏎⏎ನೀವು ವೆಬ್ ಫಿಲ್ಟರ್ ಹಿಂ� |
| 0.5862 | stack_edu | 725 | 1,797,440,675 | # n, m 값 입력⏎n, m = list(map(int, input().split()))⏎⏎# 수열 저장용 리스트 생성⏎num_list = [0] * 9⏎# 방문� |
| 0.5859 | fineweb_edu | 797 | 220,623,065 | Why a Data‐Based Decision‐Making Intervention Works in Some Schools and Not in Others⏎The use of data for adaptive, tailor‐made education can be beneficial for  |
| 0.5859 | stack_edu | 99 | 1,789,568,778 | gender = "남자"⏎⏎if gender == "남자":⏎    print("남자입니다.")⏎elif gender == "여자":⏎    print("여자입니다.")⏎else:⏎    print("논 |
