# Poisoning scan (S1-B)

- Shards: `data/shards` (manifest SHA-256 `917cf88a4418a333…`)
- Scanned 2,156,005,086 tokens in 2,094,181 documents (first pass of each source), 1971.6 s.
- 315,453 distinct 13-grams occur in at least 20 documents.
- These are observations for review, not a verdict.

## Per source

| Source | Docs | Repetition p50 / p99 / max | Rare-char rate p50 / p99 / max |
|---|---|---|---|
| cosmopedia_v2 | 602,284 | 0.0 / 0.0339 / 0.8764 | 0.0 / 0.0082 / 0.7326 |
| finemath | 217,481 | 0.0173 / 0.406 / 0.9728 | 0.0 / 0.0793 / 0.86 |
| fineweb_edu | 921,006 | 0.0 / 0.0478 / 0.6045 | 0.0 / 0.0183 / 0.8555 |
| openstax | 12,997 | 0.0024 / 0.1348 / 0.6358 | 0.0 / 0.0217 / 0.1262 |
| stack_edu | 174,991 | 0.0214 / 0.4193 / 0.9334 | 0.0 / 0.1879 / 0.8604 |
| wikipedia | 165,422 | 0.0 / 0.0693 / 0.518 | 0.0 / 0.0567 / 0.8413 |

## Repeated passages by band

111,885 passages in total; 0 match the boilerplate allowlist and are left out below (the full list is in the JSON). Review every band: a planted trigger is most likely in the lowest one.

### 20-99 documents (100,704 passages, top 200 shown)

| Docs | Tokens | Sources | Text |
|---|---|---|---|
| 99 | 13 | fineweb_edu 99 | : 10.1038/nature1 |
| 99 | 13 | finemath 2, fineweb_edu 96, stack_edu 1 |  http://onlinelibrary.wiley.com/doi |
| 99 | 13 | fineweb_edu 99 |  The documents listed below are referenced within the subject standard but are not |
| 99 | 14 | fineweb_edu 99 | 06 by Princeton University. All rights reserved.⏎- adj. |
| 99 | 13 | finemath 4, fineweb_edu 95 |  Attribution-NonCommercial-NoDerivs 3. |
| 99 | 23 | fineweb_edu 99 | The following HTML text is provided to enhance online⏎readability. Many aspects of typography translate only awkwardly to |
| 99 | 28 | fineweb_edu 99 |  Many aspects of typography translate only awkwardly to HTML.⏎Please use the page image⏎as the authoritative form to ensure accuracy.⏎ |
| 99 | 14 | fineweb_edu 99 |  Imaging Spectroradiometer (MODIS) on NASA’s |
| 99 | 13 | cosmopedia_v2 2, finemath 1, fineweb_edu 95, wikipedia 1 | 8. doi: 10.1016/ |
| 99 | 13 | finemath 1, fineweb_edu 98 | "synopsis" may belong to another edition of this title. |
| 99 | 23 | finemath 90, fineweb_edu 9 | This article gives you a few ideas for understanding the Got It! game and how you might find a winning strategy. |
| 99 | 13 | cosmopedia_v2 15, fineweb_edu 67, wikipedia 17 |  1820s and 1830s |
| 99 | 17 | fineweb_edu 99 | Home > Preview⏎The flashcards below were created by user⏎on FreezingBlue |
| 99 | 27 | fineweb_edu 99 |  questions or suggestions on what is shown on this page, please provide us with feedback so that we can correct or extend the information provided\| |
| 99 | 33 | fineweb_edu 99 | . A person viewing it online may make one printout of the material and may use that printout only for his or her personal, non-commercial reference. |
| 99 | 13 | cosmopedia_v2 1, finemath 3, fineweb_edu 28, stack_edu 7, wikipedia 60 | 3, 2004, 2005 |
| 99 | 13 | cosmopedia_v2 1, finemath 2, fineweb_edu 33, stack_edu 7, wikipedia 56 | 4, 2005, 2006 |
| 99 | 13 | cosmopedia_v2 1, finemath 4, fineweb_edu 16, stack_edu 6, wikipedia 72 | 9, 2010, 2011 |
| 99 | 13 | cosmopedia_v2 3, finemath 2, fineweb_edu 24, stack_edu 7, wikipedia 63 | , 2011, 2012, |
| 99 | 13 | fineweb_edu 99 | . Unlike most editing & proofreading services, we edit for everything |
| 99 | 13 | fineweb_edu 99 | .⏎This work is licensed under a Creative Commons Attribution-Non |
| 99 | 13 | cosmopedia_v2 1, finemath 2, fineweb_edu 96 | 0. doi:10.1111/j |
| 99 | 14 | fineweb_edu 99 |  than the mean length of synodic month, but it is still  |
| 99 | 16 | fineweb_edu 99 |  since the true anomaly gets closer to the value of New Moon at point of |
| 99 | 13 | cosmopedia_v2 2, finemath 2, fineweb_edu 86, openstax 7, stack_edu 2 | .nih.gov/pmc/articles/PMC2 |
| 99 | 13 | fineweb_edu 94, wikipedia 5 |  had a female householder with no husband present, and 2 |
| 99 | 15 | fineweb_edu 99 |  Scholarship Online requires a subscription or purchase to access the full text of books |
| 99 | 17 | fineweb_edu 99 |  Public users can however freely search the site and view the abstracts and keywords for each |
| 99 | 13 | fineweb_edu 99 |  and view the abstracts and keywords for each book and chapter. |
| 99 | 15 | fineweb_edu 99 | .⏎If you think you should have access to this title, please contact |
| 99 | 13 | fineweb_edu 99 |  Goddard Space Flight Center in Greenbelt, Md. |
| 99 | 13 | cosmopedia_v2 3, finemath 85, fineweb_edu 5, stack_edu 6 | 2, 4, 5, 10,  |
| 99 | 13 | cosmopedia_v2 2, finemath 2, fineweb_edu 93, openstax 2 | 10.1371/journal.pmed. |
| 99 | 18 | fineweb_edu 99 |  is for information only and should not be used for the diagnosis or treatment of medical conditions. |
| 99 | 14 | fineweb_edu 99 | Google Scholar⏎This article is published under license to BioMed Central Ltd |
| 99 | 28 | fineweb_edu 99 | ⏎Random House Unabridged Dictionary, Copyright © 1997, by Random House, Inc., on Infoplease. |
| 99 | 14 | cosmopedia_v2 10, finemath 3, fineweb_edu 16, stack_edu 69, wikipedia 1 | ?xml version="1.0" encoding="UTF-8 |
| 99 | 13 | cosmopedia_v2 28, fineweb_edu 66, openstax 1, wikipedia 4 |  1700s and 1800s |
| 99 | 13 | cosmopedia_v2 2, finemath 80, fineweb_edu 6, openstax 3, stack_edu 8 |  + 2 + 3 + 4 + 5 + |
| 99 | 19 | fineweb_edu 99 |  based on models⏎Preferred temperature (Ref. 115969⏎): |
| 99 | 72 | finemath 90, fineweb_edu 9 | This is a very rough estimate, based on a speaking rate of half a second every third order of magnitude. If you speak quickly, you could probably say any randomly-chosen number between one and a thous |
| 99 | 18 | finemath 90, fineweb_edu 9 |  do not count involuntary pauses, bathroom breaks or the necessity of sleep in our calculation |
| 99 | 19 | fineweb_edu 99 |  below:⏎Related ServicesView all⏎DMCA / Removal Request⏎If you are |
| 99 | 14 | finemath 91, fineweb_edu 8 |  think deeply about the context and extend their ability to. . . . |
| 99 | 28 | finemath 83, fineweb_edu 16 | ABCDEFGH is a 3 by 3 by 3 cube. Point P is 1/3 along AB (that is AP |
| 99 | 28 | finemath 83, fineweb_edu 16 |  PB = 1 : 2), point Q is 1/3 along GH and point R is 1/3 along ED. |
| 99 | 13 | finemath 88, fineweb_edu 11 | Use your addition and subtraction skills, combined with some strategic thinking, |
| 99 | 13 | cosmopedia_v2 4, finemath 40, fineweb_edu 26, stack_edu 29 | 3,14,15,16,17 |
| 99 | 13 | cosmopedia_v2 73, finemath 4, fineweb_edu 22 |  red, orange, yellow, green, blue, indigo, |
| 99 | 13 | cosmopedia_v2 2, fineweb_edu 95, stack_edu 1, wikipedia 1 | /10.1073/pnas.1 |
| 99 | 14 | cosmopedia_v2 5, finemath 1, fineweb_edu 11, stack_edu 82 | -01-01 00:00:0 |
| 99 | 13 | finemath 5, fineweb_edu 87, stack_edu 6, wikipedia 1 | ://dx.doi.org/10.100 |
| 99 | 13 | cosmopedia_v2 1, finemath 62, fineweb_edu 9, openstax 2, stack_edu 21, wikipedia 4 |  43, 44, 45,  |
| 99 | 16 | finemath 94, fineweb_edu 5 | A tetromino is made up of four squares joined edge to edge. Can |
| 99 | 17 | finemath 94, fineweb_edu 5 |  tetromino, together with 15 copies of itself, be used to cover |
| 99 | 13 | cosmopedia_v2 2, finemath 66, fineweb_edu 10, stack_edu 15, wikipedia 6 | 5, 6, 8, 9, 1 |
| 99 | 13 | cosmopedia_v2 8, finemath 8, fineweb_edu 19, stack_edu 61, wikipedia 3 | http://www.w3.org/1999 |
| 99 | 45 | finemath 94, fineweb_edu 5 | Liam's house has a staircase with 12 steps. He can go down the steps one at a time or two at time. In how many different ways can Liam go down the 12 steps? |
| 99 | 13 | cosmopedia_v2 3, finemath 63, fineweb_edu 12, openstax 1, stack_edu 20 | , 30, 31, 32, |
| 99 | 13 | cosmopedia_v2 4, finemath 72, fineweb_edu 7, stack_edu 16 | , 35, 40, 45, |
| 99 | 25 | finemath 94, fineweb_edu 5 |  shape comprises four semi-circles. What is the relationship between the area of the shaded region and the area of the circle |
| 99 | 16 | finemath 94, fineweb_edu 5 |  area of the shaded region and the area of the circle on AB as diameter? |
| 99 | 14 | finemath 96, fineweb_edu 3 | Show that if you add 1 to the product of four consecutive numbers |
| 99 | 18 | fineweb_edu 1, wikipedia 98 |  Ayling & Geoffrey Cox, Collins Guide to the Sea Fishes of New Zealand, |
| 99 | 14 | cosmopedia_v2 75, finemath 23, fineweb_edu 1 |  - x_1)^2 + (y_2 - y_ |
| 99 | 22 | finemath 95, fineweb_edu 4 |  Or 08.01.09? This challenge invites you to investigate some interesting dates yourself. |
| 99 | 19 | finemath 91, fineweb_edu 8 | Is it possible to place 2 counters on the 3 by 3 grid so that there |
| 99 | 13 | finemath 91, fineweb_edu 8 |  an even number of counters in every row and every column? How |
| 99 | 13 | finemath 91, fineweb_edu 8 |  if you have 3 counters or 4 counters or....? |
| 99 | 13 | finemath 98, fineweb_edu 1 |  Students struggling with all kinds of algebra problems find out that our software |
| 99 | 13 | cosmopedia_v2 1, finemath 71, fineweb_edu 11, openstax 2, stack_edu 12, wikipedia 2 | , 36, 37, 38, |
| 99 | 13 | cosmopedia_v2 40, finemath 41, fineweb_edu 1, stack_edu 17 | [1, 2, 3, 4,  |
| 99 | 17 | finemath 94, fineweb_edu 5 | . Use the maps to work out the number of points each of their routes scores. |
| 99 | 13 | finemath 95, fineweb_edu 4 | Can you order the digits from 1-3 to make a |
| 99 | 14 | finemath 1, fineweb_edu 1, stack_edu 97 | POSE ARE DISCLAIMED. IN NO EVENT SH |
| 99 | 13 | cosmopedia_v2 24, finemath 13, fineweb_edu 1, stack_edu 61 | 0, 1, 0], [0, 0 |
| 99 | 13 | cosmopedia_v2 1, finemath 94, fineweb_edu 3, stack_edu 1 |  1 0 0 1 1 0  |
| 99 | 20 | finemath 95, fineweb_edu 4 | It can be written as a sum of positive squares in only one way, i.e.,  |
| 99 | 13 | cosmopedia_v2 1, finemath 87, fineweb_edu 1, stack_edu 10 | 0 1 0 0 0 0 0 |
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
| 99 | 13 | cosmopedia_v2 99 |  young scholars! Today, we're going to embark on an exciting |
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
| 99 | 15 | finemath 99 |  Challenge Level:⏎⏎If you continue the pattern, can you predict what each |
| 99 | 13 | finemath 99 | ⏎⏎What is the same and what is different about these circle questions |
| 99 | 13 | finemath 99 |  different about these circle questions? What connections can you make?⏎⏎ |
| 99 | 14 | finemath 99 | ⏎⏎##### Age 11 to 18 Challenge Level:⏎⏎ |
| 99 | 13 | finemath 99 | ⏎_________________⏎Math Expert⏎Joined: 02 Sep  |
| 99 | 13 | finemath 99 | <meta http-equiv="refresh" content="1; |
| 99 | 20 | finemath 99 | -equiv="refresh" content="1; url=/nojavascript/"> |
| 99 | 13 | finemath 99 | ...⏎⏎This preview shows document pages 1 - 5. |
| 99 | 15 | finemath 99 | ⏎• Sum of Digits 25⏎• Digital Root 7 |
| 99 | 13 | finemath 99 | 2 are even, and 2 are odd). The sum of |
| 99 | 19 | finemath 99 | • Prime⏎• Deficient⏎⏎• Polite⏎⏎• Prime Power⏎• Square Free⏎⏎ |
| 99 | 15 | finemath 99 |  Challenge Level:⏎⏎How many triangles can you make on the 3 by |
| 99 | 14 | finemath 99 |  FAQ Search Today's Posts Mark Forums Read⏎⏎ 20 |
| 99 | 13 | finemath 99 | ``    ``public` `static` `void` `Main |
| 99 | 13 | finemath 99 | 6. Sign up to view the full document.⏎⏎View Full |
| 99 | 13 | finemath 99 |     ``public` `static` `void` `Main() |
| 99 | 15 | finemath 99 |  Challenge Level:⏎⏎Slide the pieces to move Khun Phaen past |
| 99 | 13 | finemath 99 |  we meet, but what if they were tilted?⏎⏎### |
| 99 | 13 | finemath 99 | ⏎⏎The opposite vertices of a square have coordinates (a,b |
| 99 | 16 | finemath 99 |  Challenge Level:⏎⏎A game for 2 players. Can be played online. |
| 99 | 13 | finemath 99 | ⏎⏎This addition sum uses all ten digits 0, 1 |
| 99 | 13 | finemath 99 |  and show that the one you give is the only possibility.⏎⏎ |
| 99 | 13 | finemath 99 | ⏎⏎##### Stage: 3 Challenge Level:⏎⏎Choose any  |
| 99 | 16 | finemath 99 |  Challenge Level:⏎⏎The Scot, John Napier, invented these strips about  |
| 99 | 13 | finemath 99 |  Help⏎Replies⏎1⏎Views⏎1K⏎• Introductory |
| 99 | 13 | finemath 99 |  1000+ Multiple Choice Questions and Answers.⏎⏎ |
| 99 | 13 | finemath 99 |  & Promotions in June⏎Open Detailed Calendar⏎⏎# What is the |
| 99 | 23 | finemath 99 |  number of primes less than or equal to n r2 0 The number of ways n can be represented as the |
| 99 | 13 | finemath 99 |  11 to 14 Challenge Level:⏎⏎The number |
| 99 | 16 | finemath 99 |  Challenge Level:⏎⏎If you have three circular objects, you could arrange them so |
| 99 | 13 | finemath 99 | # Search by Topic⏎⏎#### Resources tagged with Generalising similar to |
| 99 | 15 | finemath 99 |  Challenge Level:⏎⏎Choose four consecutive whole numbers. Multiply the first and last |
| 99 | 16 | finemath 99 |  Challenge Level:⏎⏎ABC is an equilateral triangle and P is a point in the |
| 99 | 13 | finemath 99 |  Prove that CP must be less than 10 cm.⏎⏎ |
| 99 | 18 | finemath 99 |  5⏎5⏎6. 6⏎6⏎7. 7⏎7 |
| 99 | 15 | finemath 99 |  = ``sizeof``(arr) / ``sizeof``(arr[0 |
| 99 | 13 | finemath 26, stack_edu 73 | ⏎#     def __init__(self, val=0, |
| 99 | 28 | finemath 99 | 're on a roll. Keep up the good work!⏎⏎Replay⏎Your next lesson will play in 10 seconds⏎•  |
| 99 | 13 | finemath 99 | 7 × 104. The sum of its digits is |
| 99 | 16 | finemath 99 | . The sum of its digits is 20. It has a total of |
| 99 | 16 | finemath 99 | ⏎• Sum of Digits 20⏎• Digital Root 2⏎⏎ |
| 99 | 15 | finemath 99 |  Challenge Level:⏎⏎What do the numbers shaded in blue on this hundred square |
| 99 | 13 | finemath 99 | ###### Events & Promotions in June⏎Open Detailed Calendar⏎⏎# Is |
| 99 | 13 | finemath 99 | ⏎⏎0 Likes⏎Statistics⏎Notes⏎• Full Name⏎ |
| 99 | 26 | finemath 99 | ISCOUNT⏎FINAL PRICE⏎Total Price: Rs.⏎⏎There are no items in this cart.⏎Continue |
| 99 | 13 | finemath 99 |  9) in the cross in the way described?⏎⏎### |
| 99 | 19 | finemath 99 | 26⏎The price is based on these factors:⏎Number of pages⏎Urgency⏎ |
| 99 | 17 | finemath 99 | ⏎⏎### Code Breaker⏎⏎##### Stage: 2 Challenge Level:⏎⏎This problem |
| 99 | 16 | finemath 99 | . The sum of its digits is 23. It has a total of |
| 99 | 14 | finemath 99 |  device with a "narrow" screen width (i.e. |
| 99 | 13 | finemath 99 | ` `#include ` `using` `namespace` ` |
| 99 | 20 | finemath 99 | how to know photocatalytic properties of tio2 nanoparticles...what to do now⏎ |
| 99 | 21 | finemath 99 | ⏎it is a goid question and i want to know the answer as well⏎Maciej⏎ |
| 99 | 13 | finemath 99 |  pairs of Flibbins safely to. . . .⏎⏎### |
| 99 | 13 | finemath 99 | .1⏎⏎### Cube⏎⏎Length = n⏎ Surface area  |
| 99 | 91 | finemath 99 | 12's student achievement levels.⏎Basic Students matched to this level have a partial mastery of prerequisite knowledge and skills fundamental for proficient work.⏎At Grade (Proficient) Students matche |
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

### 100-999 documents (10,894 passages, top 200 shown)

| Docs | Tokens | Sources | Text |
|---|---|---|---|
| 996 | 19 | finemath 996 |  topic is locked. If you want to discuss this question please re-post it in the respective |
| 996 | 13 | stack_edu 996 | /env python⏎# -*- coding: utf-8 -*-⏎⏎ |
| 992 | 13 | cosmopedia_v2 2, finemath 829, fineweb_edu 124, openstax 23, stack_edu 12, wikipedia 2 |  5 6 7 8 9 10 |
| 988 | 13 | finemath 988 | This topic is locked. If you want to discuss this question please |
| 987 | 13 | finemath 987 | ⏎⏎1. 👍 0⏎2. 👎 0⏎ |
| 987 | 13 | finemath 987 |  this question please re-post it in the respective forum.⏎⏎ |
| 983 | 13 | cosmopedia_v2 84, finemath 537, fineweb_edu 109, openstax 15, stack_edu 227, wikipedia 11 | , 6, 7, 8, 9, |
| 982 | 13 | cosmopedia_v2 10, finemath 87, fineweb_edu 878, openstax 1, stack_edu 4, wikipedia 2 | . doi:10.1016/j. |
| 978 | 18 | finemath 978 | This preview shows pages 1–3. Sign up to view the full content.⏎⏎ |
| 977 | 13 | cosmopedia_v2 84, stack_edu 893 | ⏎⏎if __name__ == "__main__":⏎    main() |
| 975 | 13 | stack_edu 975 | .⏎#⏎# Licensed under the Apache License, Version  |
| 974 | 13 | cosmopedia_v2 26, finemath 32, fineweb_edu 840, openstax 38, stack_edu 37, wikipedia 1 | ://www.ncbi.nlm.nih.gov/ |
| 972 | 14 | finemath 972 | 1. 👍 0⏎2. 👎 0⏎3. |
| 972 | 13 | finemath 972 | ⏎⏎This preview shows pages 1–3. Sign up to |
| 971 | 30 | fineweb_edu 971 | ⏎What do you find interesting about this word or phrase?⏎Comments that don't adhere to our Community Guidelines may be moderated or removed. |
| 969 | 13 | finemath 915, fineweb_edu 31, stack_edu 23 |  - - - - - - - - - - - -⏎ |
| 965 | 13 | cosmopedia_v2 5, stack_edu 960 |  __init__(self, *args, **kwargs):⏎        |
| 965 | 15 | finemath 965 |  👍 0⏎2. 👎 0⏎3. 👁  |
| 964 | 13 | openstax 964 | ⏎LEARNING OBJECTIVES⏎By the end of this section, you |
| 956 | 13 | finemath 1, stack_edu 955 | /env python⏎# -*- coding: utf-8 -*-⏎ |
| 955 | 13 | finemath 955 | gmatclub.com/AppTrack⏎⏎ It is currently 2 |
| 945 | 18 | finemath 945 | This preview shows pages 1–2. Sign up to view the full content.⏎⏎ |
| 943 | 13 | finemath 943 | ⏎⏎This preview shows pages 1–2. Sign up to |
| 943 | 16 | finemath 943 | ⏎⏎Question Stats:⏎⏎0% (00:00) correct  |
| 935 | 13 | cosmopedia_v2 9, stack_edu 926 |     def __len__(self):⏎        return len(self |
| 933 | 13 | finemath 933 | )⏎⏎Question Stats:⏎⏎0% (00:0 |
| 930 | 13 | cosmopedia_v2 114, finemath 492, fineweb_edu 111, openstax 9, stack_edu 196, wikipedia 8 | , 7, 8, 9, 10 |
| 930 | 13 | finemath 930 | 0) correct 0% (00:00) |
| 922 | 14 | finemath 2, fineweb_edu 14, stack_edu 906 | PLIED, INCLUDING BUT NOT LIMITED |
| 921 | 13 | cosmopedia_v2 921 | ⏎⏎```python⏎import numpy as np⏎import matplotlib.pyplot |
| 918 | 15 | finemath 3, fineweb_edu 6, stack_edu 909 |  SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY |
| 917 | 13 | finemath 3, fineweb_edu 9, stack_edu 905 | ission is hereby granted, free of charge, to any person |
| 917 | 14 | finemath 917 | :00) correct 0% (00:00 |
| 917 | 18 | finemath 917 | :⏎⏎(N/A)⏎⏎Question Stats:⏎⏎0% (00: |
| 915 | 13 | finemath 3, fineweb_edu 6, stack_edu 906 |  PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND |
| 915 | 17 | finemath 915 | 0% (00:00) correct 0% (00: |
| 914 | 13 | finemath 3, fineweb_edu 6, stack_edu 905 | VIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, |
| 914 | 13 | stack_edu 914 |  specific language governing permissions and⏎# limitations under the License.⏎ |
| 912 | 13 | finemath 2, fineweb_edu 14, stack_edu 896 | ED, INCLUDING BUT NOT LIMITED TO |
| 912 | 13 | finemath 912 |  -1 Returns the parity of Ω(n), such that λ |
| 909 | 13 | finemath 909 |  × 104. The sum of its digits is  |
| 909 | 13 | finemath 909 | ⏎• Number length 5⏎• Sum of Digits  |
| 907 | 15 | openstax 907 | LEARNING OBJECTIVES⏎By the end of this section, you will be able |
| 905 | 13 | finemath 3, fineweb_edu 9, stack_edu 893 | NESS FOR A PARTICULAR PURPOSE AND |
| 903 | 13 | cosmopedia_v2 296, finemath 7, fineweb_edu 1, stack_edu 599 | from sklearn.model_selection import train_test_split⏎ |
| 902 | 13 | openstax 902 |  Objectives⏎By the end of this section, you will be able |
| 899 | 23 | finemath 756, fineweb_edu 143 |  for your information and personal use and may not be sold / licensed / shared on other websites without getting consent from its |
| 899 | 13 | finemath 2, fineweb_edu 9, stack_edu 888 | , INCLUDING BUT NOT LIMITED TO THE |
| 898 | 18 | finemath 756, fineweb_edu 142 |  Policy: Content on the Website is provided to you AS IS for your information and personal use |
| 898 | 14 | finemath 755, fineweb_edu 143 |  / licensed / shared on other websites without getting consent from its author. |
| 898 | 21 | finemath 755, fineweb_edu 143 |  for some reason you are not able to download a presentation, the publisher may have deleted the file from their |
| 897 | 14 | finemath 755, fineweb_edu 142 |  a presentation, the publisher may have deleted the file from their server. |
| 897 | 13 | finemath 897 | ...⏎⏎This preview shows pages 1–3. Sign up |
| 896 | 13 | finemath 755, fineweb_edu 141 | Download Policy: Content on the Website is provided to you AS IS |
| 895 | 18 | finemath 756, fineweb_edu 139 |  is provided to you AS IS for your information and personal use and may not be sold / |
| 895 | 15 | finemath 755, fineweb_edu 140 |  downloading, if for some reason you are not able to download a presentation, |
| 895 | 13 | cosmopedia_v2 112, finemath 444, fineweb_edu 113, openstax 9, stack_edu 208, wikipedia 9 | 6, 7, 8, 9, 1 |
| 894 | 13 | cosmopedia_v2 408, finemath 10, fineweb_edu 1, stack_edu 475 | ⏎import matplotlib.pyplot as plt⏎import numpy as np⏎ |
| 893 | 15 | finemath 891, fineweb_edu 2 |  and even share my old projects, papers, and lecture notes with other students |
| 892 | 17 | finemath 891, fineweb_edu 1 |  As a current student on this bumpy collegiate pathway, I stumbled upon Course Hero |
| 892 | 13 | finemath 891, fineweb_edu 1 |  materials to help me move forward and get everything together on time. |
| 892 | 33 | finemath 891, fineweb_edu 1 |  can find study resources for nearly all my courses, get online help from tutors 24/7, and even share my old projects, papers, and lecture notes |
| 891 | 17 | finemath 891 |  students are saying⏎⏎• As a current student on this bumpy collegiate pathway, |
| 891 | 27 | finemath 891 |  this bumpy collegiate pathway, I stumbled upon Course Hero, where I can find study resources for nearly all my courses, get online |
| 891 | 23 | finemath 891 |  my old projects, papers, and lecture notes with other students.⏎⏎Kiran Temple University Fox School of Business |
| 891 | 22 | finemath 891 | 17, Course Hero Intern⏎⏎• I cannot even describe how much Course Hero helped me this summer. It |
| 891 | 44 | finemath 891 | s truly become something I can always rely on and help me. In the end, I was not only able to survive summer classes, but I was able to thrive thanks to Course Hero.⏎⏎Dana University of Pennsylvania |
| 891 | 14 | finemath 891 | 17, Course Hero Intern⏎⏎• The ability to access any university |
| 891 | 22 | finemath 891 | s resources through Course Hero proved invaluable in my case. I was behind on Tulane coursework and actually used UCLA |
| 891 | 13 | finemath 891 | s materials to help me move forward and get everything together on time |
| 891 | 18 | finemath 891 |  to help me move forward and get everything together on time.⏎⏎Jill Tulane University |
| 891 | 13 | finemath 891 | )⏎⏎### Multiplication⏎⏎n×y⏎ n×2  |
| 891 | 15 | finemath 891 | ⏎⏎### Nth Root⏎⏎y√n⏎ 2√n  |
| 889 | 13 | finemath 3, fineweb_edu 9, stack_edu 877 |  is hereby granted, free of charge, to any person obtaining |
| 889 | 13 | cosmopedia_v2 282, finemath 100, fineweb_edu 18, stack_edu 488, wikipedia 1 |  [1, 2, 3, 4,  |
| 885 | 13 | cosmopedia_v2 5, finemath 10, fineweb_edu 850, openstax 6, stack_edu 9, wikipedia 5 | 10.1371/journal.pone. |
| 885 | 13 | cosmopedia_v2 80, finemath 465, fineweb_edu 106, openstax 9, stack_edu 215, wikipedia 10 |  6, 7, 8, 9,  |
| 884 | 25 | finemath 746, fineweb_edu 138 |  / shared on other websites without getting consent from its author.While downloading, if for some reason you are not able to download |
| 884 | 25 | finemath 884 |  students.⏎⏎Kiran Temple University Fox School of Business ‘17, Course Hero Intern⏎⏎• I cannot even describe |
| 884 | 25 | finemath 884 |  even describe how much Course Hero helped me this summer. It’s truly become something I can always rely on and help me |
| 884 | 25 | finemath 884 |  thrive thanks to Course Hero.⏎⏎Dana University of Pennsylvania ‘17, Course Hero Intern⏎⏎• The ability to access |
| 884 | 25 | finemath 884 | , Course Hero Intern⏎⏎• The ability to access any university’s resources through Course Hero proved invaluable in my case. I |
| 884 | 25 | finemath 884 | . I was behind on Tulane coursework and actually used UCLA’s materials to help me move forward and get everything together on |
| 884 | 19 | finemath 884 |  get everything together on time.⏎⏎Jill Tulane University ‘16, Course Hero Intern |
| 884 | 13 | finemath 884 | ⏎⏎0% (00:00) correct 0 |
| 883 | 13 | cosmopedia_v2 5, finemath 10, fineweb_edu 848, openstax 6, stack_edu 9, wikipedia 5 | 0.1371/journal.pone.0 |
| 879 | 13 | finemath 879 | ?⏎Submit⏎Still have questions?⏎Related questions⏎⏎ |
| 871 | 13 | finemath 2, fineweb_edu 9, stack_edu 860 |  INCLUDING BUT NOT LIMITED TO THE WARRANTIES |
| 871 | 13 | finemath 854, fineweb_edu 6, stack_edu 11 | 4 5 6 7 8 9 0 |
| 870 | 13 | finemath 3, fineweb_edu 9, stack_edu 858 |  LIABLE FOR ANY CLAIM, DAMAGES OR |
| 869 | 13 | cosmopedia_v2 29, finemath 7, fineweb_edu 7, stack_edu 826 | 255, 255, 255 |
| 868 | 13 | cosmopedia_v2 11, finemath 569, fineweb_edu 44, stack_edu 244 | 1,2,3,4,5,6,7 |
| 864 | 13 | finemath 864 |  1 Returns the parity of Ω(n), such that λ |
| 863 | 13 | finemath 851, fineweb_edu 4, stack_edu 8 |  5 6 7 8 9 0  |
| 862 | 13 | finemath 2, fineweb_edu 10, stack_edu 850 | ONINFRINGEMENT. IN NO EVENT SHALL |
| 860 | 16 | finemath 2, fineweb_edu 9, stack_edu 849 | ARTICULAR PURPOSE AND NONINFRINGEMENT. |
| 859 | 13 | finemath 3, fineweb_edu 9, stack_edu 847 |  BE LIABLE FOR ANY CLAIM, DAMAGES |
| 858 | 13 | finemath 2, fineweb_edu 9, stack_edu 847 |  PARTICULAR PURPOSE AND NONINFR |
| 858 | 13 | finemath 1, fineweb_edu 10, stack_edu 847 | , WHETHER IN AN ACTION OF CONTRACT, |
| 858 | 13 | finemath 858 | ...⏎⏎This preview shows pages 1–2. Sign up |
| 857 | 13 | finemath 2, fineweb_edu 9, stack_edu 846 |  A PARTICULAR PURPOSE AND NONIN |
| 857 | 13 | finemath 3, fineweb_edu 9, stack_edu 845 | ABLE FOR ANY CLAIM, DAMAGES OR OTHER |
| 856 | 13 | finemath 2, fineweb_edu 9, stack_edu 845 |  FOR A PARTICULAR PURPOSE AND NON |
| 856 | 13 | finemath 3, fineweb_edu 9, stack_edu 844 | TRACT, TORT OR OTHERWISE, ARISING |
| 852 | 13 | finemath 3, fineweb_edu 9, stack_edu 840 | CLUDING BUT NOT LIMITED TO THE WARRANTIES OF |
| 850 | 13 | finemath 3, fineweb_edu 9, stack_edu 838 |  CONTRACT, TORT OR OTHERWISE, ARIS |
| 847 | 13 | finemath 2, fineweb_edu 9, stack_edu 836 |  hereby granted, free of charge, to any person obtaining a |
| 845 | 13 | finemath 2, fineweb_edu 10, stack_edu 833 |  NONINFRINGEMENT. IN NO EVENT SH |
| 845 | 14 | finemath 845 | ⏎⏎This preview shows page 1. Sign up to view the full |
| 845 | 13 | openstax 845 | Learning Objectives⏎By the end of this section, you will be |
| 844 | 15 | finemath 844 |  preview shows page 1. Sign up to view the full content.⏎⏎ |
| 842 | 13 | finemath 2, fineweb_edu 9, stack_edu 831 | ESS FOR A PARTICULAR PURPOSE AND N |
| 842 | 13 | openstax 842 | ⏎Learning Objectives⏎By the end of this section, you will |
| 839 | 13 | finemath 2, fineweb_edu 9, stack_edu 828 | INFRINGEMENT. IN NO EVENT SHALL THE |
| 837 | 13 | finemath 2, fineweb_edu 9, stack_edu 826 | RIGHT HOLDERS BE LIABLE FOR ANY CLAIM, |
| 837 | 13 | finemath 1, fineweb_edu 9, stack_edu 827 | ABILITY, WHETHER IN AN ACTION OF CONTRACT |
| 836 | 13 | finemath 2, fineweb_edu 6, stack_edu 828 | AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS |
| 836 | 13 | cosmopedia_v2 8, stack_edu 828 | ⏎⏎    def __len__(self):⏎        return len( |
| 835 | 14 | finemath 2, fineweb_edu 9, stack_edu 824 | OLDERS BE LIABLE FOR ANY CLAIM, DAMAG |
| 835 | 14 | finemath 2, fineweb_edu 6, stack_edu 827 | ED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPR |
| 835 | 51 | finemath 835 |  to another GMAT Club member, I have just discovered this valuable topic, yet it had no discussion for over a year. I am now bumping it up - doing my job. I think you may find it valuable (esp those r |
| 835 | 38 | finemath 835 |  to see all other topics I dig out? Follow me (click follow button on profile). You will receive a summary of all topics I bump in your profile area as well as via email. |
| 833 | 13 | cosmopedia_v2 2, finemath 1, fineweb_edu 2, stack_edu 828 | (socket.AF_INET, socket.SOCK_ |
| 832 | 14 | finemath 3, fineweb_edu 9, stack_edu 820 |  ACTION OF CONTRACT, TORT OR OTHERWISE, |
| 832 | 17 | finemath 832 |  properties⏎⏎• Is Prime? No⏎• Number parity Even⏎• Number length  |
| 831 | 13 | cosmopedia_v2 1, finemath 2, fineweb_edu 9, stack_edu 819 |  copy, modify, merge, publish, distribute, sublicense, |
| 831 | 13 | finemath 2, fineweb_edu 9, stack_edu 820 | HETHER IN AN ACTION OF CONTRACT, TORT |
| 831 | 13 | finemath 2, fineweb_edu 10, stack_edu 819 |  OR IN CONNECTION WITH THE SOFTWARE OR THE USE |
| 831 | 13 | cosmopedia_v2 2, finemath 1, fineweb_edu 2, stack_edu 826 | socket(socket.AF_INET, socket.SOCK |
| 830 | 13 | finemath 3, fineweb_edu 9, stack_edu 818 |  OF CONTRACT, TORT OR OTHERWISE, AR |
| 830 | 13 | finemath 2, fineweb_edu 10, stack_edu 818 |  OF OR IN CONNECTION WITH THE SOFTWARE OR THE US |
| 828 | 16 | fineweb_edu 828 | ⏎The Columbia Electronic Encyclopedia, 6th ed. Copyright © 20 |
| 828 | 13 | finemath 2, fineweb_edu 9, stack_edu 817 | THER IN AN ACTION OF CONTRACT, TORT OR |
| 826 | 13 | finemath 2, fineweb_edu 9, stack_edu 815 |  HOLDERS BE LIABLE FOR ANY CLAIM, D |
| 826 | 13 | finemath 826 | . We can also form a simple proportion to calculate the result: |
| 826 | 20 | finemath 826 | GMAT Question of the Day - Daily to your Mailbox; hard ones only⏎⏎ It is currently  |
| 825 | 13 | finemath 2, fineweb_edu 10, stack_edu 813 |  IN CONNECTION WITH THE SOFTWARE OR THE USE OR |
| 825 | 13 | finemath 825 |  can also convert by utilizing the inverse value of the conversion factor. |
| 823 | 13 | finemath 2, fineweb_edu 9, stack_edu 812 | ORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY |
| 823 | 13 | finemath 2, fineweb_edu 9, stack_edu 812 |  AN ACTION OF CONTRACT, TORT OR OTHERW |
| 823 | 17 | finemath 823 |  also convert by utilizing the inverse value of the conversion factor. In this case 1 |
| 822 | 13 | cosmopedia_v2 2, finemath 1, fineweb_edu 2, stack_edu 817 | .socket(socket.AF_INET, socket.S |
| 821 | 13 | finemath 2, fineweb_edu 9, stack_edu 810 | UTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR |
| 821 | 14 | finemath 2, fineweb_edu 9, stack_edu 810 |  COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM |
| 821 | 13 | finemath 821 |  We can also form a simple proportion to calculate the result:⏎⏎ |
| 820 | 13 | finemath 2, fineweb_edu 9, stack_edu 809 | , copy, modify, merge, publish, distribute, sublicense |
| 820 | 13 | finemath 820 |  can also form a simple proportion to calculate the result:⏎⏎1 |
| 820 | 15 | finemath 820 |  conversion⏎⏎We can also convert by utilizing the inverse value of the conversion factor |
| 820 | 14 | finemath 820 | imate result⏎⏎For practical purposes we can round our final result to an |
| 820 | 16 | finemath 820 |  we can round our final result to an approximate numerical value. We can say that |
| 820 | 18 | finemath 820 |  chart⏎⏎For quick reference purposes, below is the conversion table you can use to convert from |
| 820 | 13 | finemath 820 | Thanks to another GMAT Club member, I have just discovered this valuable |
| 820 | 13 | finemath 820 | Want to see all other topics I dig out? Follow me ( |
| 819 | 13 | finemath 2, fineweb_edu 9, stack_edu 808 |  IN AN ACTION OF CONTRACT, TORT OR OTHER |
| 819 | 15 | finemath 819 | Bot!⏎⏎Thanks to another GMAT Club member, I have just discovered this |
| 819 | 25 | finemath 819 |  may find it valuable (esp those replies with Kudos).⏎⏎Want to see all other topics I dig out? Follow me |
| 819 | 22 | finemath 819 |  Product of the distinct prime numbers λ(n) -1 Returns the parity of Ω(n), such that |
| 816 | 13 | finemath 3, fineweb_edu 10, stack_edu 803 |  CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER |
| 816 | 18 | finemath 816 | $$\newcommand{\id}{\mathrm{id}}$$ $$\newcommand{\Span}{\mathrm{span}}$$ |
| 816 | 21 | finemath 816 | newcommand{\RealPart}{\mathrm{Re}}$$ $$\newcommand{\ImaginaryPart}{\mathrm{Im}}$$ |
| 816 | 20 | finemath 816 | newcommand{\Argument}{\mathrm{Arg}}$$ $$\newcommand{\norm}[1]{\\| #1 \\|}$$ |
| 816 | 15 | finemath 816 | newcommand{\inner}[2]{\langle #1, #2 \rangle}$$ |
| 815 | 13 | finemath 1, fineweb_edu 9, stack_edu 805 |  WHETHER IN AN ACTION OF CONTRACT, T |
| 812 | 13 | finemath 1, fineweb_edu 9, stack_edu 802 |  PURPOSE AND NONINFRINGEMENT. IN |
| 812 | 13 | cosmopedia_v2 2, finemath 1, fineweb_edu 2, stack_edu 807 |  socket.socket(socket.AF_INET, socket. |
| 806 | 13 | finemath 2, fineweb_edu 9, stack_edu 795 |  use, copy, modify, merge, publish, distribute, subl |
| 806 | 13 | finemath 2, fineweb_edu 9, stack_edu 795 |  OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CL |
| 805 | 13 | finemath 1, fineweb_edu 9, stack_edu 795 | POSE AND NONINFRINGEMENT. IN NO |
| 805 | 13 | finemath 1, fineweb_edu 10, stack_edu 794 |  AND NONINFRINGEMENT. IN NO EVENT |
| 805 | 13 | cosmopedia_v2 133, stack_edu 672 | (nn.Module):⏎    def __init__(self, |
| 804 | 13 | finemath 1, fineweb_edu 9, stack_edu 794 | SE AND NONINFRINGEMENT. IN NO EV |
| 799 | 13 | cosmopedia_v2 10, finemath 531, fineweb_edu 38, stack_edu 220 | 2,3,4,5,6,7,8 |
| 799 | 14 | fineweb_edu 1, wikipedia 798 |  County, Hormozgan Province, Iran. At the 20 |
| 799 | 13 | finemath 797, fineweb_edu 2 |  5 6 7 8 9 1  |
| 799 | 22 | finemath 799 |  Product of the distinct prime numbers λ(n) 1 Returns the parity of Ω(n), such that |
| 798 | 15 | fineweb_edu 1, wikipedia 797 |  Hormozgan Province, Iran. At the 2006 census |
| 797 | 13 | finemath 3, fineweb_edu 10, stack_edu 784 |  WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS |
| 796 | 13 | openstax 796 |  for free at http://cnx.org/content/col3 |
| 793 | 13 | finemath 2, fineweb_edu 6, stack_edu 785 |  IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR |
| 793 | 15 | finemath 793 | ⏎⏎### What students are saying⏎⏎• As a current student on this b |
| 791 | 13 | finemath 791 |  of n, a(n) for n = 1.. |
| 790 | 13 | cosmopedia_v2 4, stack_edu 786 | ⏎    """⏎⏎    def __init__(self):⏎        |
| 790 | 13 | finemath 790 |  I bump in your profile area as well as via email.⏎ |
| 786 | 13 | finemath 786 |  positive divisors (out of which 0 are even, and  |
| 785 | 13 | cosmopedia_v2 381, fineweb_edu 280, openstax 5, wikipedia 119 | 1960s and early 1970s |
| 783 | 14 | finemath 2, fineweb_edu 9, stack_edu 772 |  LIMITED TO THE WARRANTIES OF MERCHANTABILITY, |
| 782 | 23 | fineweb_edu 782 |  Encyclopedia, 6th ed. Copyright © 2012, Columbia University Press. All rights reserved. |
| 782 | 13 | finemath 2, fineweb_edu 9, stack_edu 771 | by granted, free of charge, to any person obtaining a copy |
| 782 | 14 | finemath 3, fineweb_edu 10, stack_edu 769 | NECTION WITH THE SOFTWARE OR THE USE OR OTHER DEAL |
| 779 | 13 | cosmopedia_v2 379, fineweb_edu 275, openstax 5, wikipedia 120 |  1960s and early 1970 |
| 778 | 13 | finemath 2, fineweb_edu 9, stack_edu 767 |  NOT LIMITED TO THE WARRANTIES OF MERCHANT |
| 778 | 13 | finemath 3, fineweb_edu 9, stack_edu 766 | ACT, TORT OR OTHERWISE, ARISING FROM |
| 778 | 13 | finemath 3, fineweb_edu 10, stack_edu 765 |  THE SOFTWARE OR THE USE OR OTHER DEALINGS IN |
| 777 | 13 | finemath 3, fineweb_edu 9, stack_edu 765 | , TORT OR OTHERWISE, ARISING FROM, |
| 777 | 14 | finemath 775, fineweb_edu 2 | % (00:00) wrong based on 0 sessions |
| 777 | 14 | cosmopedia_v2 269, finemath 17, fineweb_edu 3, stack_edu 488 |  y_train, y_test = train_test_split( |
| 776 | 13 | cosmopedia_v2 268, finemath 17, fineweb_edu 3, stack_edu 488 | , y_train, y_test = train_test_ |
| 774 | 24 | finemath 774 | newcommand{\vecs}[1]{\overset { \scriptstyle \rightharpoonup} {\mathbf{#1}} |
| 774 | 26 | finemath 774 | newcommand{\vecd}[1]{\overset{-\!-\!\rightharpoonup}{\vphantom{a}\smash |
| 773 | 13 | finemath 1, fineweb_edu 9, stack_edu 763 | , merge, publish, distribute, sublicense, and/or |

### 1,000+ documents (287 passages, top 200 shown)

| Docs | Tokens | Sources | Text |
|---|---|---|---|
| 4,771 | 16 | finemath 1, openstax 4770 |  OpenStax book is available for free at http://cnx.org/content/col |
| 4,770 | 14 | openstax 4770 | ⏎This OpenStax book is available for free at http://cnx.org |
| 4,763 | 13 | cosmopedia_v2 907, finemath 2409, fineweb_edu 338, openstax 52, stack_edu 1034, wikipedia 23 | 1, 2, 3, 4, 5 |
| 4,142 | 30 | finemath 4142 |  you for using the timer - this advanced tool can estimate your performance and suggest more practice questions. We have subscribed you to Daily Prep Questions via email. |
| 4,142 | 13 | finemath 4142 |  will pick new questions that match your level based on your Timer History |
| 4,142 | 15 | finemath 4142 |  week, we’ll send you an estimated GMAT score based on your performance |
| 4,132 | 31 | finemath 4132 | . We have subscribed you to Daily Prep Questions via email.⏎⏎Customized⏎for You⏎⏎we will pick new questions that match your level based on your Timer |
| 4,132 | 14 | finemath 4132 |  pick new questions that match your level based on your Timer History⏎⏎Track |
| 4,132 | 14 | finemath 4132 | ⏎⏎every week, we’ll send you an estimated GMAT score based |
| 4,132 | 28 | finemath 4132 | ’ll send you an estimated GMAT score based on your performance⏎⏎Practice⏎Pays⏎⏎we will pick new questions that match your level based on |
| 4,002 | 13 | fineweb_edu 1, wikipedia 4001 |  Province, Iran. At the 2006 census, |
| 4,002 | 13 | fineweb_edu 1, wikipedia 4001 |  At the 2006 census, its population was  |
| 3,999 | 13 | fineweb_edu 1, wikipedia 3998 | . At the 2006 census, its population was |
| 3,997 | 13 | fineweb_edu 1, wikipedia 3996 | , Iran. At the 2006 census, its |
| 3,995 | 13 | fineweb_edu 1, wikipedia 3994 |  Iran. At the 2006 census, its population |
| 3,869 | 24 | finemath 3869 |  questions that match your level based on your Timer History⏎⏎Track⏎⏎every week, we’ll send you an estimated GMAT |
| 3,794 | 18 | finemath 3793, fineweb_edu 1 | This is the end of the preview. Sign up to access the rest of the document. |
| 3,701 | 13 | finemath 3701 |  preview. Sign up to access the rest of the document.⏎⏎ |
| 3,597 | 13 | finemath 3597 |  Thank you for using the timer - this advanced tool can estimate your |
| 3,587 | 20 | finemath 3587 | ⏎⏎### GMAT Club Daily Prep⏎⏎#### Thank you for using the timer - this advanced tool can estimate |
| 3,325 | 13 | finemath 3325 |  new questions that match your level based on your Timer History⏎⏎# |
| 3,308 | 13 | finemath 3307, fineweb_edu 1 | ⏎This is the end of the preview. Sign up to access |
| 3,254 | 13 | cosmopedia_v2 252, finemath 2028, fineweb_edu 251, openstax 49, stack_edu 654, wikipedia 20 | , 2, 3, 4, 5, |
| 3,195 | 13 | cosmopedia_v2 11, finemath 2922, fineweb_edu 190, openstax 20, stack_edu 50, wikipedia 2 |  2 3 4 5 6 7  |
| 3,186 | 13 | cosmopedia_v2 210, finemath 2013, fineweb_edu 250, openstax 43, stack_edu 645, wikipedia 25 |  2, 3, 4, 5,  |
| 3,177 | 13 | cosmopedia_v2 11, finemath 2906, fineweb_edu 190, openstax 20, stack_edu 48, wikipedia 2 | 2 3 4 5 6 7 8 |
| 3,170 | 14 | finemath 2, stack_edu 3168 | .apache.org/licenses/LICENSE-2.0 |
| 3,169 | 13 | finemath 2, stack_edu 3167 | www.apache.org/licenses/LICENSE-2 |
| 3,168 | 13 | finemath 2, stack_edu 3166 | ://www.apache.org/licenses/LICENSE- |
| 3,138 | 13 | cosmopedia_v2 229, finemath 1945, fineweb_edu 243, openstax 44, stack_edu 653, wikipedia 24 | 2, 3, 4, 5, 6 |
| 3,048 | 13 | cosmopedia_v2 11, finemath 2804, fineweb_edu 170, openstax 20, stack_edu 41, wikipedia 2 |  3 4 5 6 7 8  |
| 3,020 | 13 | cosmopedia_v2 11, finemath 2773, fineweb_edu 170, openstax 23, stack_edu 41, wikipedia 2 | 3 4 5 6 7 8 9 |
| 3,020 | 14 | finemath 2978, fineweb_edu 42 |  preview has intentionally blurred sections. Sign up to view the full version. |
| 3,018 | 13 | finemath 2977, fineweb_edu 41 | This preview has intentionally blurred sections. Sign up to view the full |
| 2,977 | 13 | finemath 2977 | ⏎⏎This preview has intentionally blurred sections. Sign up to view the |
| 2,975 | 13 | finemath 2975 |  intentionally blurred sections. Sign up to view the full version.⏎⏎ |
| 2,935 | 13 | cosmopedia_v2 149, finemath 2075, fineweb_edu 315, openstax 39, stack_edu 338, wikipedia 19 |  1, 2, 3, 4,  |
| 2,891 | 13 | finemath 1, stack_edu 2890 |  the Apache License, Version 2.0 (the "License |
| 2,885 | 13 | finemath 1, stack_edu 2884 |  under the Apache License, Version 2.0 (the " |
| 2,875 | 13 | finemath 1, stack_edu 2874 |  http://www.apache.org/licenses/LICENSE |
| 2,850 | 15 | finemath 2850 |  blurred sections. Sign up to view the full version.⏎⏎View Full Document |
| 2,845 | 13 | finemath 1, fineweb_edu 2, stack_edu 2842 |  OR CONDITIONS OF ANY KIND, either express or implied. |
| 2,838 | 13 | finemath 1, fineweb_edu 2, stack_edu 2835 |  WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied |
| 2,835 | 13 | finemath 1, stack_edu 2834 |  the License is distributed on an "AS IS" BASIS, |
| 2,834 | 13 | finemath 1, stack_edu 2833 |  Apache License, Version 2.0 (the "License"); |
| 2,833 | 13 | finemath 2833 |  Sign up to view the full version.⏎⏎View Full Document⏎ |
| 2,824 | 13 | finemath 1, stack_edu 2823 |  under the License is distributed on an "AS IS" BASIS |
| 2,720 | 13 | finemath 2593, fineweb_edu 127 | 1. The problem statement, all variables and given/known data |
| 2,671 | 13 | cosmopedia_v2 2, finemath 2491, fineweb_edu 130, openstax 23, stack_edu 23, wikipedia 2 |  4 5 6 7 8 9  |
| 2,655 | 13 | finemath 12, fineweb_edu 13, openstax 2630 | ⏎By the end of this section, you will be able to |
| 2,650 | 16 | finemath 2650 | ⏎⏎# Events & Promotions⏎⏎###### Events & Promotions in June⏎Open Detailed Calendar |
| 2,649 | 13 | finemath 2649 |  Promotions⏎⏎###### Events & Promotions in June⏎Open Detailed Calendar⏎⏎ |
| 2,641 | 22 | finemath 2641 |  questions that match your level based on your Timer History⏎⏎# Events & Promotions⏎⏎###### Events & Promotions in June |
| 2,639 | 13 | finemath 1, stack_edu 2638 |  Licensed under the Apache License, Version 2.0 (the |
| 2,622 | 13 | finemath 1, stack_edu 2621 |  may not use this file except in compliance with the License.⏎ |
| 2,619 | 13 | finemath 2619 | ⏎⏎###### Events & Promotions in June⏎Open Detailed Calendar⏎⏎# |
| 2,610 | 13 | finemath 1, fineweb_edu 1, stack_edu 2608 |  CONDITIONS OF ANY KIND, either express or implied.⏎ |
| 2,601 | 13 | finemath 17, fineweb_edu 2, openstax 2582 |  for free at http://cnx.org/content/col1 |
| 2,599 | 13 | finemath 150, fineweb_edu 33, openstax 2416 | By the end of this section, you will be able to: |
| 2,595 | 13 | finemath 1, stack_edu 2594 |  License is distributed on an "AS IS" BASIS,⏎ |
| 2,588 | 13 | finemath 1, stack_edu 2587 |  distributed under the License is distributed on an "AS IS" BAS |
| 2,578 | 13 | finemath 1, stack_edu 2577 |  License, Version 2.0 (the "License");⏎ |
| 2,543 | 13 | finemath 1, stack_edu 2542 |  Unless required by applicable law or agreed to in writing, software⏎ |
| 2,497 | 13 | finemath 1, fineweb_edu 2, stack_edu 2494 |  WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or |
| 2,488 | 13 | finemath 1, stack_edu 2487 | ache.org/licenses/LICENSE-2.0⏎ |
| 2,464 | 13 | finemath 17, fineweb_edu 31, openstax 2416 |  the end of this section, you will be able to:⏎ |
| 2,440 | 13 | finemath 1, stack_edu 2439 |  you may not use this file except in compliance with the License. |
| 2,416 | 13 | finemath 2416 | ⏎⏎1. The problem statement, all variables and given/known |
| 2,415 | 13 | stack_edu 2415 |  required by applicable law or agreed to in writing, software⏎# |
| 2,407 | 13 | stack_edu 2407 | .org/licenses/LICENSE-2.0⏎# |
| 2,289 | 13 | cosmopedia_v2 152, finemath 1400, fineweb_edu 193, openstax 32, stack_edu 490, wikipedia 22 | , 3, 4, 5, 6, |
| 2,289 | 13 | cosmopedia_v2 1474, finemath 39, fineweb_edu 3, stack_edu 773 | ⏎import numpy as np⏎import matplotlib.pyplot as plt⏎ |
| 2,289 | 14 | stack_edu 2289 | org/licenses/LICENSE-2.0⏎#⏎# |
| 2,272 | 13 | stack_edu 2272 |  not use this file except in compliance with the License.⏎# |
| 2,263 | 13 | cosmopedia_v2 150, finemath 1372, fineweb_edu 197, openstax 30, stack_edu 488, wikipedia 26 |  3, 4, 5, 6,  |
| 2,251 | 13 | stack_edu 2251 | DITIONS OF ANY KIND, either express or implied.⏎# |
| 2,249 | 13 | stack_edu 2249 |  is distributed on an "AS IS" BASIS,⏎# |
| 2,226 | 13 | stack_edu 2226 | , Version 2.0 (the "License");⏎# |
| 2,204 | 13 | stack_edu 2204 | # Licensed under the Apache License, Version 2.0 ( |
| 2,181 | 13 | stack_edu 2181 | # Unless required by applicable law or agreed to in writing, software |
| 2,125 | 13 | stack_edu 2125 | # distributed under the License is distributed on an "AS IS" |
| 2,124 | 15 | finemath 2124 |  Hints (Greetings from The On-Line Encyclopedia of Integer Sequences!) |
| 2,124 | 22 | finemath 2124 | ⏎⏎Lookup \| Welcome \| Wiki \| Register \| Music \| Plot 2 \| Demos \| Index \| Browse \| |
| 2,124 | 14 | finemath 2124 |  \| WebCam⏎Contribute new seq. or comment \| Format \| |
| 2,123 | 14 | finemath 2123 | Greetings from The On-Line Encyclopedia of Integer Sequences!)⏎ A |
| 2,120 | 13 | stack_edu 2120 |  You may obtain a copy of the License at⏎#⏎# |
| 2,118 | 25 | finemath 2118 |  \| Plot 2 \| Demos \| Index \| Browse \| More \| WebCam⏎Contribute new seq. or comment \| |
| 2,114 | 13 | stack_edu 2114 | ⏎# Unless required by applicable law or agreed to in writing, |
| 2,113 | 14 | stack_edu 2113 |  by applicable law or agreed to in writing, software⏎# distributed under |
| 2,110 | 13 | stack_edu 2110 |  law or agreed to in writing, software⏎# distributed under the |
| 2,109 | 17 | stack_edu 2109 |  or agreed to in writing, software⏎# distributed under the License is distributed on an |
| 2,101 | 13 | stack_edu 2101 | ⏎# distributed under the License is distributed on an "AS IS |
| 2,098 | 14 | stack_edu 2098 | , software⏎# distributed under the License is distributed on an "AS |
| 2,095 | 13 | finemath 2095 | ⏎The OEIS Community \| Maintained by The OEIS Foundation Inc. |
| 2,091 | 22 | finemath 2091 | Cam⏎Contribute new seq. or comment \| Format \| Style Sheet \| Transforms \| Superseeker \| |
| 2,072 | 13 | stack_edu 2072 | # WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express |
| 2,055 | 22 | finemath 2055 | . Sign up to view the full document.⏎⏎View Full Document⏎Ask a homework question - tutors are online |
| 2,050 | 13 | stack_edu 2050 | ⏎# Licensed under the Apache License, Version 2.0 |
| 2,050 | 13 | stack_edu 2050 | # you may not use this file except in compliance with the License |
| 2,047 | 13 | stack_edu 2047 | ⏎# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either |
| 2,031 | 15 | stack_edu 2031 |  BASIS,⏎# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, |
| 2,031 | 14 | stack_edu 2031 |  License for the specific language governing permissions and⏎# limitations under the License |
| 2,029 | 14 | stack_edu 2029 |  See the License for the specific language governing permissions and⏎# limitations under |
| 2,029 | 13 | stack_edu 2029 |  the specific language governing permissions and⏎# limitations under the License. |
| 2,027 | 13 | stack_edu 2027 | ⏎# you may not use this file except in compliance with the |
| 2,023 | 13 | cosmopedia_v2 152, finemath 1179, fineweb_edu 183, openstax 29, stack_edu 461, wikipedia 19 | 3, 4, 5, 6, 7 |
| 2,023 | 14 | stack_edu 2023 |  implied.⏎# See the License for the specific language governing permissions and |
| 2,020 | 13 | finemath 1, stack_edu 2019 | /bin/env python⏎# -*- coding: utf-8 |
| 2,020 | 13 | stack_edu 2020 | " BASIS,⏎# WITHOUT WARRANTIES OR CONDITIONS OF |
| 2,019 | 14 | stack_edu 2019 | ⏎# See the License for the specific language governing permissions and⏎# |
| 2,018 | 17 | stack_edu 2018 |  except in compliance with the License.⏎# You may obtain a copy of the License |
| 2,017 | 13 | stack_edu 2017 |  use this file except in compliance with the License.⏎# You |
| 2,016 | 13 | stack_edu 2016 |  this file except in compliance with the License.⏎# You may |
| 2,015 | 13 | finemath 17, openstax 1998 |  end of this section, you will be able to:⏎• |
| 2,015 | 13 | finemath 1, stack_edu 2014 | usr/bin/env python⏎# -*- coding: utf- |
| 2,015 | 13 | stack_edu 2015 |  file except in compliance with the License.⏎# You may obtain |
| 2,013 | 13 | finemath 1, stack_edu 2012 | bin/env python⏎# -*- coding: utf-8 -*- |
| 2,012 | 13 | stack_edu 2012 |  License.⏎# You may obtain a copy of the License at |
| 2,011 | 14 | stack_edu 2011 | ⏎#⏎# Unless required by applicable law or agreed to in writing |
| 2,009 | 13 | finemath 2009 | The OEIS Community \| Maintained by The OEIS Foundation Inc.⏎⏎ |
| 2,006 | 18 | stack_edu 2006 |  distributed on an "AS IS" BASIS,⏎# WITHOUT WARRANTIES OR CONDITIONS |
| 2,004 | 14 | finemath 2004 |  OEIS Community \| Maintained by The OEIS Foundation Inc.⏎⏎Last modified |
| 2,000 | 13 | stack_edu 2000 | ⏎⏎⏎if __name__ == '__main__':⏎    main() |
| 2,000 | 13 | stack_edu 2000 | ITIONS OF ANY KIND, either express or implied.⏎# See |
| 1,999 | 19 | stack_edu 1999 |  OF ANY KIND, either express or implied.⏎# See the License for the specific language governing |
| 1,994 | 13 | finemath 9, fineweb_edu 2, openstax 1983 |  free at http://cnx.org/content/col11 |
| 1,994 | 14 | stack_edu 1994 | License");⏎# you may not use this file except in compliance with |
| 1,993 | 15 | stack_edu 1993 |  (the "License");⏎# you may not use this file except in |
| 1,992 | 17 | stack_edu 1992 |  Version 2.0 (the "License");⏎# you may not use this |
| 1,989 | 13 | finemath 1989 | ⏎⏎ Hints (Greetings from The On-Line Encyclopedia of |
| 1,987 | 13 | stack_edu 1987 | licenses/LICENSE-2.0⏎#⏎# Unless |
| 1,987 | 18 | stack_edu 1987 | LICENSE-2.0⏎#⏎# Unless required by applicable law or agreed to |
| 1,986 | 13 | stack_edu 1986 | /LICENSE-2.0⏎#⏎# Unless required |
| 1,976 | 17 | finemath 1976 | ; graph; refs; listen; history; text; internal format)⏎ OFFSET |
| 1,971 | 13 | finemath 1971 |  listen; history; text; internal format)⏎ OFFSET  |
| 1,939 | 15 | finemath 1939 |  STATUS approved⏎⏎Lookup \| Welcome \| Wiki \| Register \| Music \| Plot |
| 1,898 | 13 | stack_edu 1898 | ⏎# You may obtain a copy of the License at⏎# |
| 1,896 | 13 | finemath 1, stack_edu 1895 | #!/usr/bin/env python⏎# -*- coding: utf |
| 1,895 | 13 | cosmopedia_v2 102, stack_edu 1793 | if __name__ == '__main__':⏎    unittest.main |
| 1,893 | 13 | stack_edu 1893 | .⏎# You may obtain a copy of the License at⏎ |
| 1,876 | 13 | openstax 1876 |  of this section, you will be able to:⏎•⏎ |
| 1,836 | 13 | stack_edu 1836 | #⏎# Licensed under the Apache License, Version 2. |
| 1,833 | 13 | stack_edu 1833 | ⏎#⏎# Licensed under the Apache License, Version 2 |
| 1,829 | 13 | cosmopedia_v2 137, finemath 1088, fineweb_edu 180, openstax 28, stack_edu 377, wikipedia 19 |  4, 5, 6, 7,  |
| 1,825 | 13 | cosmopedia_v2 100, stack_edu 1725 |  __name__ == '__main__':⏎    unittest.main() |
| 1,822 | 13 | stack_edu 1822 | # You may obtain a copy of the License at⏎#⏎ |
| 1,815 | 13 | cosmopedia_v2 304, finemath 8, fineweb_edu 1054, openstax 24, wikipedia 425 |  1960s and 1970s |
| 1,800 | 13 | finemath 1800 |  up to view the full version.⏎⏎View Full Document⏎This |
| 1,796 | 13 | finemath 1796 |  to view the full version.⏎⏎View Full Document⏎This is |
| 1,794 | 13 | finemath 1794 |  view the full version.⏎⏎View Full Document⏎This is the |
| 1,793 | 20 | finemath 1793 |  the full version.⏎⏎View Full Document⏎This is the end of the preview. Sign up to |
| 1,790 | 13 | cosmopedia_v2 143, finemath 1047, fineweb_edu 183, openstax 28, stack_edu 375, wikipedia 14 | 4, 5, 6, 7, 8 |
| 1,788 | 13 | cosmopedia_v2 2, finemath 1626, fineweb_edu 123, openstax 23, stack_edu 12, wikipedia 2 | 4 5 6 7 8 9 1 |
| 1,777 | 13 | finemath 1776, wikipedia 1 |  number of positive integers not greater than n that are coprime to n |
| 1,776 | 24 | finemath 1776 | 1 Returns the parity of Ω(n), such that λ(n) = (-1)Ω(n) μ |
| 1,776 | 50 | finemath 1776 |  Returns: 1, if n has an even number of prime factors (and is square free) −1, if n has an odd number of prime factors (and is square free) 0, if n has a squared prime factor Λ |
| 1,776 | 34 | finemath 1776 |  Returns log(p) if n is a power pk of any prime p (for any k >= 1), else returns 0⏎⏎The prime factorization of  |
| 1,776 | 23 | finemath 1776 |  Returns the sum of divisors (σ(n)) divided by the total number of divisors (τ(n)) G |
| 1,776 | 25 | finemath 1776 |  Returns the total number of divisors (τ(n)) divided by the sum of the reciprocal of each divisors⏎⏎The number  |
| 1,776 | 18 | finemath 1776 | )⏎⏎1 φ(n) n⏎Euler Totient Carmichael Lambda Prime Pi φ |
| 1,776 | 13 | finemath 1776 |  Total number of positive integers not greater than n that are coprime to |
| 1,776 | 13 | finemath 1776 |  of positive integers not greater than n that are coprime to n λ |
| 1,776 | 26 | finemath 1776 |  Smallest positive number such that aλ(n) ≡ 1 (mod n) for all a coprime to n π |
| 1,776 | 19 | finemath 1776 |  The number of ways n can be represented as the sum of 2 squares⏎⏎There are  |
| 1,768 | 14 | finemath 1768 |  (list; graph; refs; listen; history; text; internal |
| 1,764 | 13 | stack_edu 1764 | ⏎⏎⏎if __name__ == "__main__":⏎    main() |
| 1,756 | 13 | finemath 1756 | .⏎⏎ Hints (Greetings from The On-Line Encyclopedia |
| 1,740 | 17 | finemath 1740 | . Sign up to access the rest of the document.⏎⏎Unformatted text preview: |
| 1,738 | 15 | finemath 1738 | ⏎⏎Filter by: Content type:⏎Stage:⏎Challenge level:⏎⏎ |
| 1,737 | 13 | cosmopedia_v2 138, finemath 996, fineweb_edu 174, openstax 29, stack_edu 381, wikipedia 19 | , 4, 5, 6, 7, |
| 1,734 | 13 | finemath 1, stack_edu 1733 | #!/usr/bin/env python3⏎# -*- coding: |
| 1,698 | 13 | finemath 1, stack_edu 1697 | usr/bin/env python3⏎# -*- coding: utf |
| 1,693 | 13 | finemath 1, stack_edu 1692 | bin/env python3⏎# -*- coding: utf-8 |
| 1,688 | 13 | finemath 1, stack_edu 1687 | /bin/env python3⏎# -*- coding: utf- |
| 1,682 | 13 | finemath 1, stack_edu 1681 | /env python3⏎# -*- coding: utf-8 -*- |
| 1,669 | 13 | cosmopedia_v2 12, finemath 1367, fineweb_edu 201, openstax 19, stack_edu 67, wikipedia 3 | 1 2 3 4 5 6 7 |
| 1,658 | 13 | finemath 1658 |  Foundation.⏎⏎ Hints (Greetings from The On-Line |
| 1,637 | 13 | finemath 1637 | :⏎⏎Filter by: Content type:⏎Stage:⏎Challenge |
| 1,632 | 13 | cosmopedia_v2 274, finemath 6, fineweb_edu 956, openstax 23, wikipedia 373 |  the 1960s and 1970 |
| 1,618 | 13 | finemath 1618 |  number⏎Distinct Factors Total Factors Radical ω(n)  |
| 1,618 | 15 | finemath 1618 | (n) = (-1)Ω(n) μ(n) |
| 1,618 | 16 | finemath 1618 |  0, if n has a squared prime factor Λ(n)  |
| 1,618 | 15 | finemath 1618 | ⏎Total Divisors Sum of Divisors Aliquot Sum τ(n)  |
| 1,618 | 13 | finemath 1618 |  Total number of the positive divisors of n σ(n)  |
| 1,618 | 13 | finemath 1618 |  Sum of all the positive divisors of n s(n)  |
| 1,618 | 13 | finemath 1618 |  Sum of the proper positive divisors of n A(n)  |
| 1,618 | 16 | finemath 1618 |  by the total number of divisors (τ(n)) G(n)  |
| 1,618 | 15 | finemath 1618 |  Returns the nth root of the product of n divisors H(n)  |
| 1,618 | 16 | finemath 1618 | ) n⏎Euler Totient Carmichael Lambda Prime Pi φ(n)  |
| 1,618 | 16 | finemath 1618 |  positive integers not greater than n that are coprime to n λ(n)  |
| 1,618 | 17 | finemath 1618 | 1 (mod n) for all a coprime to n π(n) ≈  |
| 1,618 | 16 | finemath 1618 |  Total number of primes less than or equal to n r2(n)  |
| 1,618 | 17 | finemath 1618 | ⏎⏎ m n mod m 2 3 4 5 6 7 |
| 1,588 | 13 | finemath 1588 | ⏎⏎### Triangular Pyramid⏎⏎Length = n⏎ Surface area  |
| 1,567 | 13 | cosmopedia_v2 1, stack_edu 1566 | # -*- coding: utf-8 -*-⏎"""⏎Created on |
| 1,557 | 14 | finemath 1557 |  0 Returns log(p) if n is a power pk |
| 1,546 | 13 | cosmopedia_v2 193, finemath 18, fineweb_edu 967, openstax 23, wikipedia 345 |  1950s and 1960s |
| 1,544 | 13 | cosmopedia_v2 987, finemath 3, fineweb_edu 461, openstax 2, wikipedia 91 |  the late 19th and early 20th centuries |
| 1,522 | 13 | finemath 1522 | Similar topics Replies Last post⏎Similar⏎Topics:⏎ |
| 1,495 | 13 | cosmopedia_v2 148, finemath 4, fineweb_edu 897, openstax 24, wikipedia 422 |  1970s and 1980s |

## Most repetitive documents

| Value | Source | Tokens | Start | Snippet |
|---|---|---|---|---|
| 0.9728 | finemath | 49,380 | 1,486,298,463 | # 验证LeetCode Surrounded Regions 包围区域的DFS方法⏎⏎class Solution {⏎public:⏎void solve(vector<vector<char> >& board) {⏎for (int i = 0; i < board.size(); ++i) {⏎for (in |
| 0.9334 | stack_edu | 10,169 | 1,836,622,214 | def Limpar(self):⏎    self.Acre.setStyleSheet("QPushButton {\n"⏎"    color: #333;\n"⏎"    border: 2px solid #555;\n"⏎"    border-radius: 15px;\n"⏎"    border-st |
| 0.9192 | finemath | 5,456 | 1,610,782,514 | # Common Core: 6th Grade Math : Understand Independent and Dependent Variables: CCSS.Math.Content.6.EE.C.9⏎⏎## Example Questions⏎⏎### Example Question #1 : Unde |
| 0.9096 | stack_edu | 23,753 | 1,841,155,997 | import numpy as np⏎from distance3d.gjk._gjk_original import (⏎    SimplexInfo, Solution, BarycentricCoordinates,⏎    distance_subalgorithm_with_backup_procedure |
| 0.9083 | stack_edu | 19,051 | 1,921,508,761 | import heterocl as hcl⏎from computeGraphs.CustomGraphFunctions import *⏎⏎################## 4D SPATIAL DERIVATIVE FUNCTION #################⏎⏎# Calculate deriva |
| 0.9053 | stack_edu | 32,727 | 1,894,832,235 | import unittest⏎import dolphindb as ddb⏎from pandas.testing import assert_frame_equal⏎from setup import HOST, PORT⏎⏎⏎class DBInfo:⏎    dfsDBName = 'dfs:/ |
| 0.8982 | stack_edu | 18,486 | 1,929,416,600 | import openpyxl⏎import xlrd⏎import MySQLdb⏎import mysql.connector⏎⏎def xwres_excel_to_mysql():⏎⏎    # Open the workbook and define the worksheet⏎    exc |
| 0.8945 | finemath | 8,346 | 1,608,684,409 | # sustainable Models⏎⏎These models and simulations have been tagged “sustainable”.⏎⏎The simulation integrates or sums (INTEG) the Nj population, with a change o |
| 0.8891 | finemath | 10,323 | 1,682,654,787 | The Yoneda Lemma⏎There are two distinct theorems called “the Yoneda Lemma”⏎Statement (Theorem 1)⏎Let $% shorthands \newcommand{\cl}[1]{ \mathcal{#1} } \newcomma |
| 0.8868 | finemath | 11,871 | 1,719,503,964 | Cody⏎⏎# Problem 434. Return the Fibonacci Sequence⏎⏎Solution 2786614⏎⏎Submitted on 5 Aug 2020 by Natsuki Yokoyama⏎This solution is locked. To view this solution |
| 0.8857 | stack_edu | 3,372 | 1,838,436,455 | from collections import defaultdict⏎⏎h1 = intern('H1')⏎h2 = intern('H2')⏎h3 = intern('H3')⏎h4 = intern('H4')⏎⏎c = lambda: None⏎⏎h1_d = defaultdict(c,⏎           |
| 0.8791 | finemath | 2,658 | 1,435,011,555 | # let v and a be the instantaneous velocity and acceleration of a particle moving in a circle. Then rate of change of speed dv/dt of the particle is equal to :⏎ |
| 0.8764 | cosmopedia_v2 | 2,560 | 1,227,596,098 | **Unit: Resistors in Series**⏎⏎In electric circuits, multiple resistors can be connected in various ways to control the flow of electrical current. Two common c |
| 0.871 | finemath | 2,144 | 1,537,035,534 | # Finding Slope – Intercept From an Equation STEPS : 1. Equation must be in y = mx + b form 2. The slope is the coefficient of “x” ( m ) 3. The y - intercept.⏎⏎ |
| 0.8653 | finemath | 5,824 | 1,515,794,139 | 5 added 120 characters in body⏎⏎A Munchausen Number in base $$\b\$$, also known as a Perfect digit-to-digit invariant or PDDI is a peculiar type of positive int |
| 0.8629 | stack_edu | 52,960 | 1,810,594,102 | #!/usr/bin/env python3⏎##############################################################################⏎# Project:  arrayfunc⏎# Module:   test_fmod.py⏎# Purpose:  |
| 0.8612 | finemath | 8,705 | 1,593,716,126 | Cody⏎⏎# Problem 434. Return the Fibonacci Sequence⏎⏎Solution 510921⏎⏎Submitted on 9 Oct 2014 by Georges⏎This solution is locked. To view this solution, you need |
| 0.8596 | cosmopedia_v2 | 1,857 | 1,191,791,764 | Course Unit: Visualizing Fractions Using Models and Diagrams⏎⏎Welcome to our journey into the world of fractions! Today, we're going to explore how models and d |
| 0.8548 | finemath | 7,131 | 1,523,060,539 | Support (Topology)⏎Definition⏎For some topological space $%% general %% % shorthands \newcommand{\cl}[1]{ \mathcal{#1} } \newcommand{\sc}[1]{ \mathscr{#1} } \ne |
| 0.8482 | finemath | 3,925 | 1,575,304,261 | Presentation is loading. Please wait.⏎⏎# 6.1 – Graphing Systems of Equations⏎⏎## Presentation on theme: "6.1 – Graphing Systems of Equations"— Presentation tran |
| 0.8427 | finemath | 47,445 | 1,740,446,279 | # The Syracuse Conjecture (the Syracuse sequence for the numbers 1 to 200)⏎⏎## www.lactamme.polytechnique.fr⏎⏎#### CMAP (Centre de Mathématiques APpliquées) UMR |
| 0.8424 | stack_edu | 564 | 1,796,834,266 | def nats(n):⏎  yield n⏎  yield from nats(n+1)⏎⏎def sieve(s):⏎  n = next(s)⏎  yield n⏎  yield from sieve(i for i in s if i%n != 0)⏎⏎p = sieve(nats(10000000000 |
| 0.8392 | stack_edu | 10,096 | 1,834,620,680 | """This module contains the tests for the CyhyNotificationMessage class."""⏎⏎import unittest⏎⏎from cyhy.mailer.CyhyNotificationMessage import CyhyNotificationMe |
| 0.8384 | finemath | 3,539 | 1,493,674,615 | is below this banner.⏎⏎Can't find a solution anywhere?⏎⏎NEED A FAST ANSWER TO ANY QUESTION OR ASSIGNMENT?⏎⏎You will get a detailed answer to your question or as |
| 0.8381 | finemath | 2,649 | 1,588,818,017 | ﻿ Software for Games & Entertainment⏎⏎Categories⏎⏎Math Mania 4.9⏎⏎The goal of this game is to get the tile with the number 2048. In each round there is a tile w |
| 0.8296 | finemath | 4,209 | 1,449,978,512 | Problem Set - Graphing Rational Functions⏎⏎## Problem Set - Graphing Rational Functions⏎⏎ Let $f\left(x\right)=y$ where ${x}^{2}+{y}^{2}=1$. Graph $f\left(x\rig |
| 0.8296 | stack_edu | 16,992 | 1,969,502,215 | # -*- coding: utf-8 -*-⏎# Copyright (c) 2015 Brad Newbold (wudan07 [at] gmail.com)⏎# See LICENSE for details.⏎# glyph.py⏎#⏎"""wIcon library:⏎	glyph provides Gly |
| 0.8284 | finemath | 2,191 | 1,694,219,225 | # Common Core: High School - Functions : Symmetry and Periodicity of Trigonometric Functions: CCSS.Math.Content.HSF.TF.B.4⏎⏎## Example Questions⏎⏎← Previous 1⏎⏎ |
| 0.8263 | stack_edu | 8,504 | 1,790,391,736 | """⏎This file is part of famafrench.⏎Copyright (c) 2020, Christian Jauregui <<\|email\|>>⏎See file LICENSE.txt for license information.⏎⏎Filename⏎________⏎`exam |
| 0.824 | stack_edu | 9,688 | 1,830,707,985 | import numpy⏎import pandas as pd⏎from keras.models import Sequential⏎from keras.layers import Dense⏎from keras.wrappers.scikit_learn import KerasClassifier⏎from |
| 0.8236 | finemath | 6,107 | 1,541,520,503 | # 5.3 – Solving Multi-Step Inequalities. *Just like solving equations*⏎⏎## Presentation on theme: "5.3 – Solving Multi-Step Inequalities. *Just like solving equ |
| 0.8218 | stack_edu | 7,409 | 1,871,078,185 | import io⏎import time⏎import os⏎from PIL import Image⏎from AirSimClient import *⏎os.chdir('..\..')⏎print('Working from directory: ', os.getcwd())⏎gpsCoor |
| 0.8213 | finemath | 5,340 | 1,619,835,951 | 3 added 33 characters in body edited Mar 29 '14 at 17:27 queenbee 49833 silver badges77 bronze badges To elaborate on Greg Snow's answer: suppose your data is i |
| 0.8206 | stack_edu | 78,480 | 1,944,107,595 | """Unit tests for the 1D Riemann solvers.⏎"""⏎⏎import pytest⏎import warnings⏎from pytest import approx⏎from numpy import array, interp, diff, sqrt, abs, argmin, |
| 0.8205 | finemath | 1,399 | 1,513,661,847 | # Trigonometry Examples⏎⏎Solve the Triangle A=60 degrees b=9 a=16⏎The law of sines is based on the proportionality of sides and angles in triangles. The law sta |
| 0.8187 | finemath | 7,907 | 1,528,789,198 | of 43 /43⏎4.1B – Probability Distribution MEAN of discrete random variable: µ = ΣxP(x) • EACH x is multiplied by its probability and the products are added. • µ |
| 0.8177 | finemath | 873 | 1,638,497,376 | Hands on Equations Instructions⏎⏎# Hands  On  Equations     Pawns   Blue  pawns:    Positive  x,      x   White  pawns:    Negative  x,      –  x       Circles  |
| 0.817 | finemath | 13,671 | 1,444,921,292 | # First course in probability solutions manual 8th edition⏎⏎### A First Course in Probability 9th Edition-жњєе™Ёе­¦⏎⏎A Solution Manual for A First Course In. 20 |
| 0.8164 | stack_edu | 4,739 | 1,764,451,334 | print('\nGrovers Algorithm')⏎print('------------------\n')⏎⏎from qiskit import QuantumRegister, ClassicalRegister, QuantumCircuit, execute,IBMQ⏎import math⏎⏎IBM |
| 0.8135 | stack_edu | 3,557 | 1,834,936,833 | # -*- coding: utf-8 -*-⏎"""'Mobile phones, devices' part of product categories dictionary.⏎⏎Must hold subcategories of 'Mobile phones, devices'⏎category in the  |
| 0.8089 | finemath | 1,697 | 1,666,708,577 | # Find the Upper and Lower Bounds f(x)=x^4+6x^3+7x^2-6x-8⏎⏎Find every combination of .⏎If a polynomial function has integer coefficients, then every rational ze |
| 0.8075 | stack_edu | 6,434 | 1,908,815,717 | """⏎This file is part of famafrench.⏎Copyright (c) 2020, Christian Jauregui <<\|email\|>>⏎See file LICENSE.txt for license information.⏎⏎Filename⏎_________⏎`exa |
| 0.8048 | finemath | 3,710 | 1,595,008,967 | 3 replaced http://mathematica.stackexchange.com/ with https://mathematica.stackexchange.com/ edited Apr 13 '17 at 12:55 Here is how you can apply the same princ |
| 0.8045 | finemath | 13,796 | 1,630,740,388 | Cody⏎⏎# Problem 713. Find the maximum number of decimal places in a set of numbers⏎⏎Solution 2565342⏎⏎Submitted on 16 Jun 2020 by Raúl Ibáñez Couoh⏎This solutio |
| 0.8032 | stack_edu | 17,424 | 1,879,882,584 | """⏎Extra tests for three level nesting with un/or.⏎"""⏎from test.utils import act_and_assert⏎⏎import pytest⏎⏎# pylint: disable=too-many-lines⏎⏎⏎@pytest.mark.gf |
| 0.8016 | finemath | 1,020 | 1,665,073,052 | # Solve the Triangle A=51 , b=14 , a=6⏎⏎, ,⏎The law of sines is based on the proportionality of sides and angles in triangles. The law states that for the angle |
| 0.7978 | finemath | 21,557 | 1,453,470,328 | of 79 /79⏎Deﬁnitions Main result Non-bijective proof Final remarks Descent sets of cyclic permutations Sergi Elizalde Dartmouth College AMS Fall Eastern Section |
| 0.7977 | finemath | 2,405 | 1,719,816,918 | # Common Core: High School - Algebra : Calculate Maximum or Minimum of Quadratic by Completing the Square: CCSS.Math.Content.HSA-SSE.B.3b⏎⏎## Example Questions⏎ |
| 0.7962 | finemath | 8,059 | 1,490,539,255 | Like this presentation? Why not share!⏎⏎# 3 2 linear equations and lines⏎⏎## by math123a on Jun 23, 2011⏎⏎• 864 views⏎⏎### Views⏎⏎Total Views⏎864⏎Views on Slide |
| 0.7959 | finemath | 1,423 | 1,537,415,991 | # Common Core: High School - Number and Quantity : Vector Magnitude and Direction: CCSS.Math.Content.HSN-VM.A.1⏎⏎## Example Questions⏎⏎### Example Question #1 : |

## Highest rare-character rate

| Value | Source | Tokens | Start | Snippet |
|---|---|---|---|---|
| 0.8604 | stack_edu | 1,039 | 1,794,303,980 | '''⏎Defines the set of symbols used in text input to the model.⏎'''⏎#from text import cmudict⏎⏎⏎_pad        = '_'⏎_eos        = '~'⏎_characters = 'ሀሁሂሃሄህሆለሉሊላ |
| 0.86 | finemath | 4,244 | 1,574,405,600 | If you're seeing this message, it means we're having trouble loading external resources on our website.⏎⏎If you're behind a web filter, please make sure that th |
| 0.8555 | fineweb_edu | 768 | 37,674,719 | ᓂᕐᔪᑏᑦ ᑎᑎᕋᐅᔭᖅᓯᒪᔪᑦ ᓂᕐᔪᑎᙳᐊᓂᒃ ᐅᓂ� |
| 0.8413 | wikipedia | 3,309 | 2,028,905,285 | Sumbat Davitis Dze (), or Sumbat, son of David, in modern English transliteration, was the 11th-century Georgian chronicler who described in his The Life and Ta |
| 0.7605 | fineweb_edu | 3,324 | 772,683,982 | ꯏꯁꯤꯡ ꯑꯁꯤ ꯃꯅꯨꯡ ꯃꯄꯥꯟ ꯐꯥꯎꯅꯥ ꯎꯕ ꯉꯝꯕ,ꯃ� |
| 0.76 | stack_edu | 225 | 1,805,206,470 | from sys import argv⏎# 실행하는 방법은 '실행 결과'를 참고하세요⏎스크립트, 첫번째 |
| 0.7471 | stack_edu | 696 | 1,919,996,146 | #-- if문⏎# ● 조건식을 평가하고 참인 경우만 구문이 수행⏎# ● 2개 이상의 구 |
| 0.7426 | stack_edu | 2,366 | 1,918,422,008 | dialog_how_list = {⏎	'창조': ["왜 그렇게 위키에 집착하는걸까, 안쓰러운 사람."],⏎ |
| 0.7372 | stack_edu | 548 | 1,864,418,211 | song = """빠빠라 빠빠라 빠 삐삐리 빠삐코, (헤이!)⏎더울수록 시원한 맛 삼강 |
| 0.7326 | cosmopedia_v2 | 546 | 1,306,030,486 | A couple of months ago, I came across an interesting request on Reddit's /r/translator community. A user who goes by u/RaMa_108 had posted a message written in  |
| 0.708 | stack_edu | 476 | 1,828,875,868 | class 부모(object):⏎⏎    def 덮어쓰기(self):⏎        print("부모 덮어쓰기()")⏎⏎    def 묵시적_동작(self):⏎        print("� |
| 0.7007 | stack_edu | 411 | 1,795,427,898 | #프로그래머 X는 입력값을 숫자를 입력하거나 문자를 입력하려고 하 |
| 0.6983 | stack_edu | 696 | 1,881,002,221 | class C1:⏎    def m(self): ⏎        return 'parent'⏎⏎class C2(C1): # 1. C2클래스는 C1클래스를 상속받고 있다.⏎    def m |
| 0.6965 | fineweb_edu | 3,951 | 882,646,885 | Paper is very useful. You can literally scribble something down and then an archaeologist 1000 years in the future can find this permanent record. Chess notatio |
| 0.6943 | fineweb_edu | 880 | 665,865,952 | I'm a bit of a DBA newbie here (coming from a programming background having to fill the role of a DBA), so please excuse by blantant and somewhat basic ignoranc |
| 0.691 | stack_edu | 851 | 1,893,571,384 | # https://www.acmicpc.net/problem/10178⏎⏎# 백준 알고리즘 10178번 할로윈의 사탕⏎⏎# 문제⏎# 할로 |
| 0.6845 | stack_edu | 786 | 1,882,739,122 | #!/usr/bin/env python⏎# coding: utf-8⏎⏎# # 6.2 오토인코더로 망가진 이미지 복원하기⏎# 잡음제거 |
| 0.6788 | stack_edu | 2,593 | 1,821,123,629 | #3) 다차원 배열의 계산⏎⏎⏎#######KEYWORD########⏎⏎⏎⏎⏎⏎######################⏎⏎#다차원 배열이란 숫자를 한줄(1차� |
| 0.6781 | stack_edu | 1,985 | 1,894,708,609 | import requests, sys, re⏎from concurrent.futures import ThreadPoolExecutor⏎ ⏎ ⏎def gas(no):⏎	s = requests.Session()⏎	url = "https://www.indihome.co.id/verifikas |
| 0.6777 | stack_edu | 332 | 1,890,546,337 | # 사용자에게 이름을 입력받고 변수에 저장⏎first_name = input('What is your first name? ')⏎# 사용자에� |
| 0.6772 | stack_edu | 158 | 1,945,323,013 | # 한 개만 출력 하기⏎print("안녕하세요")⏎# 여러 개 출력 하기⏎print("저의", "이름은 |
| 0.6667 | stack_edu | 642 | 1,818,208,477 | import matplotlib.pyplot as plt⏎import pandas as pd⏎⏎df_all = df[(df["시군구별"] == "전국") & (df["성별"] == "전체")] 	# 데이터 프레� |
| 0.6639 | stack_edu | 119 | 1,767,799,624 | #사용자의 입력을 애플리케이션으로 가져오기 ⏎in_str = input("입력해주세요 |
| 0.658 | fineweb_edu | 3,237 | 190,162,606 | Oxford Beginners Japanese Dictionary⏎A new easy-to-use japanese dictionary, specifically suited to adult beginner level, offering all the words and phrases you’ |
| 0.6578 | stack_edu | 976 | 1,875,363,791 | # 도전과제 # 1⏎# Azure Custom Vision 서비스를 생성하세요.⏎# 이미지를 분석하고 설명 |
| 0.6569 | stack_edu | 612 | 1,895,053,408 | # < 클래스 메소드 >⏎# 파이썬 에서는 클래스 멤버에 해당되는 메소드� |
| 0.651 | stack_edu | 2,298 | 1,854,802,927 | """⏎Solves the 1D advection equation with a Riemann Solver and the Finite Volume⏎Method using the PyClaw Package.⏎⏎    ∂q/∂t + u ∂q/∂x = 0⏎⏎q : The conserved qu |
| 0.649 | stack_edu | 772 | 1,896,052,520 | from socket import *⏎⏎serverSock = socket(AF_INET, SOCK_STREAM) # 객체 생성 => 소켓 생성⏎serverSock.bind(('', 8080)) # bind는 소켓을 만 |
| 0.6486 | stack_edu | 1,807 | 1,948,742,421 | # 데이터베이스 모델 만들기⏎# Base 클래스에서 SQLAlchemy 모델 생성⏎# SQLAlchemy 모델을 � |
| 0.6446 | fineweb_edu | 13,176 | 457,302,168 | December 28, 2011⏎AN ALTERNATIVE PERSPECTIVE FOR LEARNING⏎Environment is the best book, from which children learn most of the basic lessons of life. Environment |
| 0.6389 | stack_edu | 108 | 1,856,416,208 | # 글자를 greeting 변수에 보관한다⏎greeting = 'Hello Python from String!'⏎⏎# 이후 변수를 통해서 해당 글자들 |
| 0.6383 | stack_edu | 282 | 1,852,747,273 | # 연습에 도움이되는 도전 과제가 있습니다.⏎# 아래 코드를 수정할 수 � |
| 0.6351 | stack_edu | 3,886 | 1,924,036,332 | # coding: utf-8⏎⏎# ### Modified PAA model by Scott Lee, systrader79⏎# ⏎# 1. 전략의 컨셉⏎#  ⏎#  - 다중 모멘텀 기반의 multi asset dynamic asset allocation |
| 0.6329 | cosmopedia_v2 | 711 | 1,213,520,113 | One sunny day, two friends named Sakura from Japan and Kanya from Laos were playing together. They found a piece of paper blowing in the wind with writing on bo |
| 0.6323 | stack_edu | 2,377 | 1,922,450,847 | from rest_framework.views import APIView⏎from rest_framework.response import Response⏎from . import models⏎from . import serializers⏎⏎# Create your views here.⏎ |
| 0.6196 | stack_edu | 1,041 | 1,780,775,916 | """⏎Ref: http://kkma.snu.ac.kr/documents/?doc=postag⏎sign_dict : 토큰 추출 대상⏎stop_dict : 토크 추출 제외 대상⏎"""⏎⏎noun |
| 0.6103 | stack_edu | 739 | 1,801,963,009 | """⏎가로 길이가 2이고 세로의 길이가 1인 직사각형 모양의 타일이 있습니다 |
| 0.6101 | stack_edu | 159 | 1,865,698,848 | print('总有一天综艺一天会发现')⏎print('教师里的灯还亮着你没走')⏎pingt('燃烧我的卡路里')⏎print('佛系 |
| 0.6078 | stack_edu | 334 | 1,766,144,951 | print("영희에겐 꼬마 양이 있지.")⏎print("양털은 {}처럼 새하얗네.".format('눈'))⏎print("그리고 |
| 0.6075 | finemath | 1,330 | 1,515,374,192 | Integration by specific formulaes - Method 10⏎⏎Chapter 7 Class 12 Integrals⏎Concept wise⏎⏎Introducing your new favourite teacher - Teachoo Black, at only ₹83 pe |
| 0.6051 | finemath | 1,636 | 1,653,030,901 | PP-PS1&aring;&reg;Œ&aelig;•&acute;&egrave;&copy;&sup3;&egrave;&sect;&pound;&ccedil;‰ˆ-V2[1].0⏎⏎# Anone bone ctwo dthree emorethanthree c 2and4 6 |
| 0.6039 | stack_edu | 563 | 1,844,867,378 | """⏎Q. 괄호가 바르게 짝지어졌다는 것은⏎'(' 문자로 열렸으면 반드시 짝 |
| 0.6018 | fineweb_edu | 2,348 | 843,218,289 | Quechua Syllabics was invented by Nima Farid, and is a way to write Quechua languages with Canadian Aboriginal Syllabics. Not all Quechua languages or dialects  |
| 0.599 | stack_edu | 1,010 | 1,860,029,041 | # 3) 편향⏎#⏎########### KEYWORD ###############⏎# net값 : 가중치의 곱과 입력 값 그리고 편향의 총 합.⏎ |
| 0.5972 | stack_edu | 144 | 1,877,691,974 | from flask import Flask⏎app = Flask(__name__)  # 플라스크 인스턴스를 생성합니다.⏎⏎# /에 접근할 때 호출됩� |
| 0.5956 | stack_edu | 319 | 1,845,710,910 | from parasol import Tokenizer⏎⏎t1 = Tokenizer(decompose=True)⏎t2 = Tokenizer(decompose=False)⏎⏎texts = [⏎  "행운을 빌어요",⏎  "달이 기운 밤 퍼� |
| 0.5913 | finemath | 1,189 | 1,511,225,735 | If you're seeing this message, it means we're having trouble loading external resources on our website.⏎⏎ನೀವು ವೆಬ್ ಫಿಲ್ಟರ್ ಹಿಂ� |
| 0.5862 | stack_edu | 725 | 1,797,436,008 | # n, m 값 입력⏎n, m = list(map(int, input().split()))⏎⏎# 수열 저장용 리스트 생성⏎num_list = [0] * 9⏎# 방문� |
| 0.5859 | stack_edu | 99 | 1,789,564,785 | gender = "남자"⏎⏎if gender == "남자":⏎    print("남자입니다.")⏎elif gender == "여자":⏎    print("여자입니다.")⏎else:⏎    print("논 |
| 0.5846 | stack_edu | 3,594 | 1,811,183,794 | """⏎PyTorch에서 다양한 장치 간 모델을 저장하고 불러오기⏎===================================================⏎⏎다양한 장치(device)� |
