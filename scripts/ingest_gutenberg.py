"""Download and ingest full public-domain motivational classics (Project Gutenberg).

"Books with the actual text in them, and a lot more data": these titles are in
the public domain, so the complete text is ingested legally. Each book is one
/ingest call; the header-aware chunker splits it into passages that the vector,
lexical, fuzzy and literal lanes then index. Idempotent by content hash, so an
interrupted run resumes for free and re-runs re-embed nothing.

The stripped plain text is also written to data/motivation/books/<id>.txt so the
same corpus can be committed to the dataset repo.

Usage (API up, ROOT_TOKEN in env):
  python scripts/ingest_gutenberg.py [--only 4507,2680] [--no-ingest]
"""

import argparse
import os
import sys
import time
from pathlib import Path

import httpx


def post_with_retry(client: httpx.Client, path: str, payload: dict, tries: int = 6) -> httpx.Response:
    """POST that rides out the intermittent 4xx/5xx on very large documents.

    Big single-document ingests occasionally return a transient 422/500 (a race
    with a prior still-running server-side ingest, or an upstream embedding
    hiccup) that clears within ~20s. Back off over ~90s across the attempts
    rather than abort the batch; a short 14s window was sometimes too tight.
    """
    delay = 3.0
    for attempt in range(1, tries + 1):
        response = client.post(path, json=payload)
        if response.status_code < 400 or attempt == tries:
            return response
        time.sleep(delay)
        delay *= 2
    return response

BOOKS: list[tuple[int, str, str]] = [
    (4507, "As a Man Thinketh", "James Allen"),
    (2680, "Meditations", "Marcus Aurelius"),
    (368, "Acres of Diamonds", "Russell Conwell"),
    (148, "The Autobiography of Benjamin Franklin", "Benjamin Franklin"),
    (16643, "Essays, First Series (incl. Self-Reliance)", "Ralph Waldo Emerson"),
    (132, "The Art of War", "Sun Tzu"),
    (205, "Walden, and On the Duty of Civil Disobedience", "Henry David Thoreau"),
    (21291, "Pushing to the Front", "Orison Swett Marden"),
    (935, "Self-Help", "Samuel Smiles"),
    (216, "Tao Te Ching", "Laozi"),
    (58585, "The Prophet", "Kahlil Gibran"),
    (59844, "The Science of Getting Rich", "Wallace D. Wattles"),
    (2541, "Character", "Samuel Smiles"),
    (1570, "The Power of Concentration", "William Walker Atkinson"),
    (43855, "The Way to Wealth (Poor Richard Improved)", "Benjamin Franklin"),
    (10661, "Discourses of Epictetus with the Encheiridion", "Epictetus"),
    (2945, "Essays, Second Series", "Ralph Waldo Emerson"),
    (4363, "Beyond Good and Evil", "Friedrich Nietzsche"),
    (3794, "On Benefits", "Seneca"),
    (14418, "Thrift", "Samuel Smiles"),
    (8438, "The Nicomachean Ethics", "Aristotle"),
    (56463, "Bacon's Essays, and Wisdom of the Ancients", "Francis Bacon"),
    (4286, "Mastery of Self for Wealth, Power, Success", "Frank C. Haddock"),
    (57651, "Ambition and Success", "Orison Swett Marden"),
    (2274, "How to Live on 24 Hours a Day", "Arnold Bennett"),
    (12811, "The Human Machine", "Arnold Bennett"),
    (1232, "The Prince", "Niccolo Machiavelli"),
    (1653, "The Imitation of Christ", "Thomas a Kempis"),
    (3330, "The Analects of Confucius", "Confucius"),
    (64576, "Minor Dialogues and On Clemency", "Seneca"),
    (3600, "Essays of Michel de Montaigne (Complete)", "Michel de Montaigne"),
    (55201, "The Republic", "Plato"),
    (13160, "An Iron Will", "Orison Swett Marden"),
    (21622, "Architects of Fate", "Orison Swett Marden"),
    (18394, "Cheerfulness as a Life Power", "Orison Swett Marden"),
    (14209, "The Kybalion", "Three Initiates"),
    (7452, "Autobiography of a Yogi", "Paramahansa Yogananda"),
    (10741, "The Wisdom of Life", "Arthur Schopenhauer"),
    (59, "Discourse on the Method", "Rene Descartes"),
    (14328, "The Consolation of Philosophy", "Boethius"),
    (60484, "Character Building", "Booker T. Washington"),
    (2376, "Up from Slavery", "Booker T. Washington"),
    (74878, "The Game of Life and How to Play It", "Florence Scovel Shinn"),
    (23559, "In Tune with the Infinite", "Ralph Waldo Trine"),
    (14312, "What All the World's A-Seeking", "Ralph Waldo Trine"),
    (5657, "The Practice of the Presence of God", "Brother Lawrence"),
    (2808, "Treatises on Friendship and Old Age", "Cicero"),
    (16287, "Talks to Teachers on Psychology", "William James"),
    (621, "The Varieties of Religious Experience", "William James"),
    (56020, "The Power of Truth", "William George Jordan"),
    (6911, "The Majesty of Calmness", "William George Jordan"),
    (51469, "Self-Control, Its Kingship and Majesty", "William George Jordan"),
    (69258, "Society and Solitude", "Ralph Waldo Emerson"),
    (36898, "Increasing Personal Efficiency", "Russell H. Conwell"),
    (7224, "Within You is the Power", "Henry Thomas Hamblin"),
    (10390, "The Edinburgh Lectures on Mental Science", "Thomas Troward"),
    (25638, "The Hidden Power and Other Papers upon Mental Science", "Thomas Troward"),
    (23347, "Mental Efficiency, and Other Hints to Men and Women", "Arnold Bennett"),
    (77894, "The Conquest of Happiness", "Bertrand Russell"),
    (13877, "Poise: How to Attain It", "D. Starke"),
    (17195, "A Message to Garcia", "Elbert Hubbard"),
    (27203, "Self Mastery Through Conscious Autosuggestion", "Emile Coue"),
    (21502, "Fundamentals of Prosperity", "Roger Ward Babson"),
    (41478, "Memory: How to Develop, Train, and Use It", "William Walker Atkinson"),
    (22739, "The Human Aura", "William Walker Atkinson"),
    (26659, "The Will to Believe", "William James"),
    (16317, "The Art of Public Speaking", "J. Berg Esenwein"),
    (1293, "Sesame and Lilies", "John Ruskin"),
    (8581, "The Art of Money Getting", "P. T. Barnum"),
    (12257, "The Go-Getter", "Peter B. Kyne"),
    (14589, "Certain Success", "Norval A. Hawkins"),
    (26716, "The Crown of Wild Olive", "John Ruskin"),
    (36541, "Unto This Last", "John Ruskin"),
    (41901, "The Victorious Attitude", "Orison Swett Marden"),
    (20513, "How to Succeed; Or, Stepping-Stones to Fame and Fortune", "Orison Swett Marden"),
    (9944, "The Conquest of Fear", "Basil King"),
    (17110, "The Young Man and the World", "Albert J. Beveridge"),
    (31622, "Optimism: An Essay", "Helen Keller"),
    (2397, "The Story of My Life", "Helen Keller"),
    (15000, "The Life of Reason", "George Santayana"),
    (10740, "The Way of Peace", "James Allen"),
    (2017, "The Dhammapada", "Anonymous"),
    (2388, "The Bhagavad-Gita (Song Celestial)", "Edwin Arnold"),
    (871, "The Golden Sayings of Epictetus", "Epictetus"),
    (46389, "The Sayings of Confucius", "Confucius"),
    (33815, "The Wisdom of Confucius", "Confucius"),
    (17976, "Autobiography of Andrew Carnegie", "Andrew Carnegie"),
    (12096, "Bushido, the Soul of Japan", "Inazo Nitobe"),
    (5116, "Pragmatism", "William James"),
    (6138, "Life and Habit", "Samuel Butler"),
    (71683, "Miscellanies", "Ralph Waldo Emerson"),
    (58821, "The Strenuous Life", "Theodore Roosevelt"),
    (33917, "The Science of Being Well", "Wallace D. Wattles"),
    (30601, "How to Analyze People on Sight", "Elsie Lincoln Benedict"),
    (8077, "The Mind in the Making", "James Harvey Robinson"),
    (1575, "The Foundations of Personality", "Abraham Myerson"),
    (29339, "The Practice of Autosuggestion", "C. Harry Brooks"),
    (33076, "Applied Psychology: Driving Power of Thought", "Warren Hilton"),
    (28359, "Applied Psychology: Making Your Own World", "Warren Hilton"),
    (17829, "The Trained Memory", "Warren Hilton"),
    (22489, "Power of Mental Imagery", "Warren Hilton"),
    (1319, "Increasing Human Efficiency in Business", "Walter Dill Scott"),
    (12649, "Analyzing Character", "Katherine M. H. Blackford"),
    (12508, "The Meaning of Good", "G. Lowes Dickinson"),
    (45113, "Nuggets of the New Thought", "William Walker Atkinson"),
    (41510, "The Psychology of Salesmanship", "William Walker Atkinson"),
    (26364, "Reincarnation and the Law of Karma", "William Walker Atkinson"),
    (66496, "The Omnipotent Self: A Study in Self-Deception and Self-Cure", "Paul Bousfield"),
    (23640, "Little Journeys to the Homes of the Great Philosophers", "Elbert Hubbard"),
    (23595, "Little Journeys to the Homes of the Great, Volume 11", "Elbert Hubbard"),
    (12933, "Little Journeys to the Homes of the Great, Volume 01", "Elbert Hubbard"),
    (13911, "Little Journeys to the Homes of the Great, Volume 03", "Elbert Hubbard"),
    (37423, "How We Think", "John Dewey"),
    (41386, "Human Nature and Conduct", "John Dewey"),
    (852, "Democracy and Education", "John Dewey"),
    (57628, "The Principles of Psychology, Volume 1", "William James"),
    (15154, "Psychology and Industrial Efficiency", "Hugo Munsterberg"),
    (23092, "The Simple Life", "Charles Wagner"),
    (35895, "The Gospel of Buddha", "Paul Carus"),
    (8920, "The Light of Asia", "Edwin Arnold"),
    (1600, "Symposium", "Plato"),
    (20768, "Memories and Studies", "William James"),
    (1656, "Apology", "Plato"),
    (1658, "Phaedo", "Plato"),
    (1672, "Gorgias", "Plato"),
    (1750, "Laws", "Plato"),
    (1591, "Protagoras", "Plato"),
    (1636, "Phaedrus", "Plato"),
    (1643, "Meno", "Plato"),
    (6762, "Politics: A Treatise on Government", "Aristotle"),
    (12628, "Selections from the Prose Works", "Matthew Arnold"),
    (30256, "The Heart of the New Thought", "Ella Wheeler Wilcox"),
    (6667, "Poems of Power", "Ella Wheeler Wilcox"),
    (61152, "Four Minute Essays, Volume 10", "Frank Crane"),
    (2479, "The Friendly Road: New Adventures in Contentment", "David Grayson"),
    (10593, "Great Possessions", "David Grayson"),
    (21793, "Obiter Dicta, Second Series", "Augustine Birrell"),
    (64059, "How They Succeeded: Life Stories of Successful Men", "Orison Swett Marden"),
    (41519, "Thought-Culture; Or, Practical Mental Training", "William Walker Atkinson"),
    (37068, "Successward: A Young Man's Book for Young Men", "Edward William Bok"),
    (31494, "The Young Man in Business", "Edward William Bok"),
    (1576, "Life of P. T. Barnum", "Joel Benton"),
    (13142, "Self-Development and the Way to Power", "L. W. Rogers"),
    (20731, "Quiet Talks on Power", "S. D. Gordon"),
    (13196, "Quiet Talks on Prayer", "S. D. Gordon"),
    (15510, "Advice to Young Men", "William Cobbett"),
    (48175, "Little Visits with Great Americans, Volume 2", "Orison Swett Marden"),
    (24518, "Extraordinary Popular Delusions and the Madness of Crowds", "Charles Mackay"),
    (1998, "Thus Spake Zarathustra", "Friedrich Nietzsche"),
    (38145, "Human, All Too Human", "Friedrich Nietzsche"),
    (52190, "Ecce Homo", "Friedrich Nietzsche"),
    (52263, "The Twilight of the Idols; The Antichrist", "Friedrich Nietzsche"),
    (52319, "The Genealogy of Morals", "Friedrich Nietzsche"),
    (52915, "The Will to Power (Books III and IV)", "Friedrich Nietzsche"),
    (10715, "Counsels and Maxims", "Arthur Schopenhauer"),
    (10732, "Studies in Pessimism", "Arthur Schopenhauer"),
    (10731, "The Art of Controversy", "Arthur Schopenhauer"),
    (23639, "Plutarch's Morals", "Plutarch"),
    (674, "Lives of the Noble Grecians and Romans", "Plutarch"),
    (26159, "Past and Present", "Thomas Carlyle"),
    (5500, "The Advancement of Learning", "Francis Bacon"),
    (2434, "New Atlantis", "Francis Bacon"),
    (45988, "Novum Organum", "Francis Bacon"),
    (10615, "An Essay Concerning Human Understanding, Volume 1", "John Locke"),
    (6312, "Representative Men: Seven Lectures", "Ralph Waldo Emerson"),
    (75942, "Lectures and Biographical Sketches", "Ralph Waldo Emerson"),
    (71393, "Letters and Social Aims", "Ralph Waldo Emerson"),
    (12843, "Poems", "Ralph Waldo Emerson"),
    (47001, "De Officiis (On Duties)", "Cicero"),
    (14988, "Tusculan Disputations", "Cicero"),
    (69174, "The Golden Verses of Pythagoras", "Fabre d'Olivet"),
    (10827, "Discourses on the First Decade of Titus Livius", "Niccolo Machiavelli"),
    (4212, "Culture and Anarchy", "Matthew Arnold"),
    (44795, "Aids to Reflection", "Samuel Taylor Coleridge"),
    (7291, "The Two Paths", "John Ruskin"),
    (35898, "The Seven Lamps of Architecture", "John Ruskin"),
    (59456, "Fors Clavigera, Volume 1", "John Ruskin"),
    (3020, "Table Talk: Essays on Men and Manners", "William Hazlitt"),
    (30201, "In Praise of Folly", "Desiderius Erasmus"),
    (2130, "Utopia", "Thomas More"),
    (586, "Religio Medici", "Thomas Browne"),
    (10800, "The Anatomy of Melancholy", "Robert Burton"),
    (46333, "The Social Contract and Discourses", "Jean-Jacques Rousseau"),
    (11136, "A Discourse Upon the Origin of Inequality", "Jean-Jacques Rousseau"),
    (3296, "The Confessions of St. Augustine", "Augustine of Hippo"),
    (60333, "Selections from the Writings of Kierkegaard", "Soren Kierkegaard"),
    (1322, "Leaves of Grass", "Walt Whitman"),
    (5427, "Emile; or, On Education", "Jean-Jacques Rousseau"),
    (5682, "Fundamental Principles of the Metaphysic of Morals", "Immanuel Kant"),
    (5683, "The Critique of Practical Reason", "Immanuel Kant"),
    (9662, "An Enquiry Concerning Human Understanding", "David Hume"),
    (5827, "The Problems of Philosophy", "Bertrand Russell"),
    (2529, "The Analysis of Mind", "Bertrand Russell"),
    (25447, "Mysticism and Logic and Other Essays", "Bertrand Russell"),
    (34901, "On Liberty", "John Stuart Mill"),
    (3800, "Ethics", "Benedict de Spinoza"),
    (1016, "On the Improvement of the Understanding", "Benedict de Spinoza"),
    (4724, "Three Dialogues Between Hylas and Philonous", "George Berkeley"),
    (38427, "The World as Will and Idea, Volume 1", "Arthur Schopenhauer"),
    (10378, "Autobiography", "John Stuart Mill"),
    (27083, "The Subjection of Women", "John Stuart Mill"),
    (2940, "Evolution and Ethics, and Other Essays", "Thomas Henry Huxley"),
    (65545, "The Making of a Man", "James W. Lee"),
    (1022, "Walking", "Henry David Thoreau"),
    (4232, "A Week on the Concord and Merrimack Rivers", "Henry David Thoreau"),
    (386, "Virginibus Puerisque, and Other Papers", "Robert Louis Stevenson"),
    (425, "Familiar Studies of Men and Books", "Robert Louis Stevenson"),
    (614, "Across the Plains, with Other Memories and Essays", "Robert Louis Stevenson"),
    (16769, "Orthodoxy", "G. K. Chesterton"),
    (470, "Heretics", "G. K. Chesterton"),
    (1717, "What's Wrong with the World", "G. K. Chesterton"),
    (8092, "Tremendous Trifles", "G. K. Chesterton"),
    (11557, "On Compromise", "John Morley"),
    (59430, "Essays in Idleness", "Agnes Repplier"),
    (10343, "The Works of Charles and Mary Lamb, Volume 2 (Essays of Elia)", "Charles Lamb"),
    (39269, "Winterslow: Essays and Characters", "William Hazlitt"),
    (55932, "The Collected Works of William Hazlitt, Volume 1", "William Hazlitt"),
    (12030, "The Spectator, Volumes 1, 2 and 3", "Joseph Addison"),
    (59256, "The Collected Works of William Hazlitt, Volume 2", "William Hazlitt"),
    (61763, "The Collected Works of William Hazlitt, Volume 4", "William Hazlitt"),
    (58408, "The Collected Works of William Hazlitt, Volume 7", "William Hazlitt"),
    (59506, "The Collected Works of William Hazlitt, Volume 8", "William Hazlitt"),
    (40196, "The Oxford Book of American Essays", "Various"),
    (60286, "The Collected Works of William Hazlitt, Volume 3", "William Hazlitt"),
    (64823, "The Collected Works of William Hazlitt, Volume 5", "William Hazlitt"),
    (66129, "The Collected Works of William Hazlitt, Volume 6", "William Hazlitt"),
    (57385, "The Collected Works of William Hazlitt, Volume 9", "William Hazlitt"),
    (66734, "The Collected Works of William Hazlitt, Volume 10", "William Hazlitt"),
    (72168, "The Collected Works of William Hazlitt, Volume 11", "William Hazlitt"),
    (16739, "The Greatest Thing in the World and Other Addresses", "Henry Drummond"),
    (23334, "Natural Law in the Spiritual World", "Henry Drummond"),
    (8534, "Daily Strength for Daily Needs", "Mary Wilder Tileston"),
    (34654, "Character and Opinion in the United States", "George Santayana"),
    (17771, "Winds of Doctrine: Studies in Contemporary Opinion", "George Santayana"),
    (48429, "Soliloquies in England, and Later Soliloquies", "George Santayana"),
    (18359, "The Story of My Boyhood and Youth", "John Muir"),
    (53040, "The Art of Living", "Robert Grant"),
    (24754, "Wit and Wisdom of Don Quixote", "Miguel de Cervantes"),
    (21130, "Book of Wise Sayings", "W. A. Clouston"),
    (1325, "Twenty Years at Hull House", "Jane Addams"),
    (408, "The Souls of Black Folk", "W. E. B. Du Bois"),
    (61953, "The Story of My Life and Work", "Booker T. Washington"),
    (23, "Narrative of the Life of Frederick Douglass", "Frederick Douglass"),
    (202, "My Bondage and My Freedom", "Frederick Douglass"),
    (2044, "The Education of Henry Adams", "Henry Adams"),
    (35950, "Lives of Poor Boys Who Became Famous", "Sarah Knowles Bolton"),
    (55353, "Boys Who Became Famous Men", "Harriet Pearl Skinner"),
    (35489, "Famous Men of Science", "Sarah Knowles Bolton"),
    (725, "Men of Invention and Industry", "Samuel Smiles"),
    (16332, "A Short Life of Abraham Lincoln", "John G. Nicolay"),
    (12081, "Lives of Girls Who Became Famous", "Sarah Knowles Bolton"),
    (39012, "Famous American Statesmen", "Sarah Knowles Bolton"),
    (57666, "Famous Leaders Among Men", "Sarah Knowles Bolton"),
    (50772, "Famous Givers and Their Gifts", "Sarah Knowles Bolton"),
    (13778, "Little Journeys to the Homes of the Great, Volume 2", "Elbert Hubbard"),
    (18118, "Little Journeys to the Homes of the Great, Volume 4", "Elbert Hubbard"),
    (13619, "Little Journeys to the Homes of the Great, Volume 5", "Elbert Hubbard"),
    (6306, "Little Journeys to the Homes of the Great, Volume 6", "Elbert Hubbard"),
    (6449, "Little Journeys to the Homes of the Great, Volume 9", "Elbert Hubbard"),
    (20318, "Little Journeys to the Homes of the Great, Volume 14", "Elbert Hubbard"),
    (23761, "Little Journeys to the Homes of the Great, Volume 7", "Elbert Hubbard"),
    (18936, "Little Journeys to the Homes of the Great, Volume 10", "Elbert Hubbard"),
    (19080, "Little Journeys to the Homes of the Great, Volume 12", "Elbert Hubbard"),
    (23458, "Little Journeys to the Homes of the Great, Volume 13", "Elbert Hubbard"),
    (39380, "Famous European Artists", "Sarah Knowles Bolton"),
    (979, "Heroes of the Telegraph", "John Munro"),
    (15161, "Great Fortunes, and How They Were Made", "James Dabney McCabe"),
    (38329, "The Romance of Industry and Invention", "Robert Cochrane"),
    (56075, "Seneca's Morals of a Happy Life", "Seneca"),
    (9105, "Reflections; or, Sentences and Moral Maxims", "La Rochefoucauld"),
    (4349, "Wisdom and Destiny", "Maurice Maeterlinck"),
    (48217, "The Treasure of the Humble", "Maurice Maeterlinck"),
    (19711, "The Buried Temple", "Maurice Maeterlinck"),
    (22775, "Psychotherapy", "Hugo Munsterberg"),
    (652, "Rasselas, Prince of Abyssinia", "Samuel Johnson"),
    (43656, "The Works of Samuel Johnson, Volume 2 (The Rambler)", "Samuel Johnson"),
    (12050, "The Works of Samuel Johnson, Volume 4", "Samuel Johnson"),
    (2010, "The Autobiography of Charles Darwin", "Charles Darwin"),
    (10592, "Adventures in Friendship", "David Grayson"),
    (37858, "Leaves in the Wind", "A. G. Gardiner"),
    (34176, "Proverb Lore", "F. Edward Hulme"),
    (10835, "Dr. Johnson's Works: Life, Poems, and Tales, Volume 1", "Samuel Johnson"),
    (11397, "The Works of Samuel Johnson, Volume 3", "Samuel Johnson"),
    (11768, "The Works of Samuel Johnson, Volume 5", "Samuel Johnson"),
    (24218, "The Works of Samuel Johnson, Volume 8", "Samuel Johnson"),
    (6173, "The Note-Books of Samuel Butler", "Samuel Butler"),
    (1906, "Erewhon; Or, Over the Range", "Samuel Butler"),
    (49009, "The Tatler, Volume 4", "Richard Steele"),
    (18804, "Prose Masterpieces from Modern Essayists, Volume 3", "Various"),
    (12515, "Selected English Letters (XV-XIX Centuries)", "Various"),
    (13645, "The Tatler, Volume 1", "Richard Steele"),
    (45769, "The Tatler, Volume 2", "Richard Steele"),
    (31645, "The Tatler, Volume 3", "Richard Steele"),
    (3318, "Days with Sir Roger De Coverley", "Joseph Addison"),
    (48026, "The Sir Roger de Coverley Papers", "Joseph Addison"),
    (2791, "Essays and Tales", "Joseph Addison"),
    (2665, "The Professor at the Breakfast-Table", "Oliver Wendell Holmes"),
    (2689, "Over the Teacups", "Oliver Wendell Holmes"),
    (3134, "Backlog Studies", "Charles Dudley Warner"),
    (21628, "Imaginary Conversations and Poems: A Selection", "Walter Savage Landor"),
    (751, "The Autocrat of the Breakfast-Table", "Oliver Wendell Holmes"),
    (1562, "Little Rivers: A Book of Essays in Profitable Idleness", "Henry Van Dyke"),
    (1603, "The Blue Flower", "Henry Van Dyke"),
    (1139, "Fisherman's Luck and Some Other Uncertain Things", "Henry Van Dyke"),
    (24285, "Days Off, and Other Digressions", "Henry Van Dyke"),
    (1048, "The Ruling Passion: Tales of Nature and Human Nature", "Henry Van Dyke"),
    (29314, "Out-of-Doors in the Holy Land", "Henry Van Dyke"),
    (10395, "Joy and Power: Three Messages with One Meaning", "Henry Van Dyke"),
    (40482, "The Meaning of Faith", "Harry Emerson Fosdick"),
    (131, "The Pilgrim's Progress", "John Bunyan"),
    (25457, "Manhood of Humanity", "Alfred Korzybski"),
    (12799, "Quiet Talks with World Winners", "S. D. Gordon"),
    (12529, "Quiet Talks on Service", "S. D. Gordon"),
    (18486, "Quiet Talks on Following the Christ", "S. D. Gordon"),
    (18392, "Thoughts I Met on the Highway", "Ralph Waldo Trine"),
    (5775, "Problems of Conduct: An Introductory Survey of Ethics", "Durant Drake"),
    (4511, "The Life of the Bee", "Maurice Maeterlinck"),
    (48504, "The Double Garden", "Maurice Maeterlinck"),
    (67625, "Gleanings from Maeterlinck", "Maurice Maeterlinck"),
    (66893, "Mountain Paths", "Maurice Maeterlinck"),
    (12641, "The Queen of the Air", "John Ruskin"),
    (19980, "A Joy For Ever", "John Ruskin"),
    (31196, "Time and Tide by Weare and Tyne", "John Ruskin"),
    (42917, "The Eagle's Nest", "John Ruskin"),
    (25897, "Aratra Pentelici", "John Ruskin"),
    (7952, "The Pleasures of Life", "John Lubbock"),
    (23593, "Lectures on Architecture and Painting", "John Ruskin"),
    (20204, "The Storm-Cloud of the Nineteenth Century", "John Ruskin"),
    (18371, "Giotto and His Works in Padua", "John Ruskin"),
    (3725, "Famous Men of the Middle Ages", "John H. Haaren"),
    (6168, "Fifty Famous People: A Book of Short Stories", "James Baldwin"),
    (16931, "Four American Leaders", "Charles William Eliot"),
    (26423, "Great Men and Famous Women, Volume 3", "Charles F. Horne"),
    (29286, "Noble Deeds of the World's Heroines", "Henry Charles Moore"),
    (1091, "On Heroes, Hero-Worship, and the Heroic in History", "Thomas Carlyle"),
    (13435, "On the Choice of Books", "Thomas Carlyle"),
    (52534, "True Manliness", "Thomas Hughes"),
    (79039, "The Manliness of Christ", "Thomas Hughes"),
    (26597, "How to Behave: A Pocket Manual", "Samuel R. Wells"),
    (28163, "The Higher Powers of Mind and Spirit", "Ralph Waldo Trine"),
    (38873, "The Gentle Reader", "Samuel McChord Crothers"),
    (73172, "The Pardoner's Wallet", "Samuel McChord Crothers"),
    (15866, "Humanly Speaking", "Samuel McChord Crothers"),
    (35584, "Aphorisms and Reflections from the Works of T. H. Huxley", "Thomas Henry Huxley"),
    (64985, "Men, Women, and Books", "Augustine Birrell"),
    (18135, "Dreamthorp", "Alexander Smith"),
    (4613, "At Large", "Arthur Christopher Benson"),
    (4614, "From a College Window", "Arthur Christopher Benson"),
    (13739, "Shandygaff", "Christopher Morley"),
    (22699, "Pipefuls", "Christopher Morley"),
    (4615, "The Upton Letters", "Arthur Christopher Benson"),
    (30326, "The Thread of Gold", "Arthur Christopher Benson"),
    (20423, "Joyous Gard", "Arthur Christopher Benson"),
    (28713, "Beside Still Waters", "Arthur Christopher Benson"),
    (4652, "Escape, and Other Essays", "Arthur Christopher Benson"),
    (1205, "The Colour of Life", "Alice Meynell"),
    (4611, "Where No Fear Was: A Book About Fear", "Arthur Christopher Benson"),
    (4612, "The Altar Fire", "Arthur Christopher Benson"),
    (60783, "The House of Quiet: An Autobiography", "Arthur Christopher Benson"),
    (15964, "The Child of the Dawn", "Arthur Christopher Benson"),
    (65692, "Progress and Achievements of the Colored People", "Kelly Miller"),
    (74243, "Many Furrows", "A. G. Gardiner"),
    (47429, "Windfalls", "A. G. Gardiner"),
    (1276, "The Rhythm of Life, and Other Essays", "Alice Meynell"),
    (78949, "The Second Person Singular, and Other Essays", "Alice Meynell"),
    (63346, "On", "Hilaire Belloc"),
    (7432, "On Nothing & Kindred Subjects", "Hilaire Belloc"),
    (61076, "On Everything", "Hilaire Belloc"),
    (7354, "On Something", "Hilaire Belloc"),
    (7352, "First and Last", "Hilaire Belloc"),
    (13367, "Hills and the Sea", "Hilaire Belloc"),
    (7373, "The Path to Rome", "Hilaire Belloc"),
    (13448, "The Pleasures of Ignorance", "Robert Lynd"),
    (73174, "Old Lamps for New", "E. V. Lucas"),
    (9656, "Alarms and Discursions", "G. K. Chesterton"),
    (2015, "A Miscellany of Men", "G. K. Chesterton"),
    (11505, "All Things Considered", "G. K. Chesterton"),
    (14203, "Varied Types", "G. K. Chesterton"),
    (12491, "Twelve Types", "G. K. Chesterton"),
    (20897, "A Short History of England", "G. K. Chesterton"),
    (2134, "Utopia of Usurers and Other Essays", "G. K. Chesterton"),
    (67639, "William Blake", "G. K. Chesterton"),
    (12600, "Old and New Masters", "Robert Lynd"),
    (59018, "Points of View", "Agnes Repplier"),
    (73041, "Compromises", "Agnes Repplier"),
    (16722, "Americans and Others", "Agnes Repplier"),
    (58942, "In the Dozy Hours, and Other Papers", "Agnes Repplier"),
    (71362, "Counter-Currents", "Agnes Repplier"),
    (72434, "Varia", "Agnes Repplier"),
    (34462, "Adventures and Enthusiasms", "E. V. Lucas"),
    (7237, "Roving East and Roving West", "E. V. Lucas"),
    (1994, "Adventures Among Books", "Andrew Lang"),
    (2018, "The Library", "Andrew Lang"),
    (12244, "In the Name of the Bodleian, and Other Essays", "Augustine Birrell"),
    (75928, "Self and Self-Management", "Arnold Bennett"),
    (14653, "The Feast of St. Friend", "Arnold Bennett"),
    (13852, "Literary Taste: How to Form It", "Arnold Bennett"),
    (12743, "The Author's Craft", "Arnold Bennett"),
    (15717, "Books and Persons", "Arnold Bennett"),
    (887, "Intentions", "Oscar Wilde"),
    (33979, "Miscellaneous Aphorisms; The Soul of Man", "Oscar Wilde"),
    (921, "De Profundis", "Oscar Wilde"),
    (51374, "The Golden Gems of Life", "Smith C. Ferguson"),
    (4225, "First and Last Things: A Confession of Faith and Rule of Life", "H. G. Wells"),
    (7058, "Mankind in the Making", "H. G. Wells"),
    (1046, "God, the Invisible King", "H. G. Wells"),
    (44867, "The Discovery of the Future", "H. G. Wells"),
    (11502, "An Englishman Looks at the World", "H. G. Wells"),
    (33889, "The Salvaging of Civilization", "H. G. Wells"),
    (24313, "Once a Week", "A. A. Milne"),
    (13441, "The Sunny Side", "A. A. Milne"),
    (38280, "Modern Essays", "Various"),
    (67878, "Gods of Modern Grub Street", "Arthur St. John Adcock"),
    (53538, "Prejudices, First Series", "H. L. Mencken"),
    (53467, "Prejudices, Second Series", "H. L. Mencken"),
    (19355, "A Book of Prefaces", "H. L. Mencken"),
    (1270, "In Defense of Women", "H. L. Mencken"),
    (18948, "Damn! A Book of Calumny", "H. L. Mencken"),
    (27163, "Suspended Judgments: Essays on Books and Sensations", "John Cowper Powys"),
    (26933, "Visions and Revisions: A Book of Literary Devotions", "John Cowper Powys"),
    (6424, "A Modern Utopia", "H. G. Wells"),
    (19229, "Anticipations", "H. G. Wells"),
    (4341, "Mutual Aid: A Factor of Evolution", "Peter Kropotkin"),
    (381, "Memories and Portraits", "Robert Louis Stevenson"),
    (516, "The Silverado Squatters", "Robert Louis Stevenson"),
    (30598, "The Works of Robert Louis Stevenson, Swanston Edition, Vol. 9", "Robert Louis Stevenson"),
    (30990, "The Works of Robert Louis Stevenson, Swanston Edition, Vol. 16", "Robert Louis Stevenson"),
    (30849, "The Works of Robert Louis Stevenson, Swanston Edition (a)", "Robert Louis Stevenson"),
    (30393, "The Works of Robert Louis Stevenson, Swanston Edition (b)", "Robert Louis Stevenson"),
    (30527, "The Works of Robert Louis Stevenson, Swanston Edition (c)", "Robert Louis Stevenson"),
    (31012, "The Works of Robert Louis Stevenson, Swanston Edition (d)", "Robert Louis Stevenson"),
    (30700, "The Works of Robert Louis Stevenson, Swanston Edition (e)", "Robert Louis Stevenson"),
    (31809, "The Works of Robert Louis Stevenson, Swanston Edition (f)", "Robert Louis Stevenson"),
    (30714, "The Works of Robert Louis Stevenson, Swanston Edition (g)", "Robert Louis Stevenson"),
    (30659, "The Works of Robert Louis Stevenson, Swanston Edition (h)", "Robert Louis Stevenson"),
    (31291, "The Works of Robert Louis Stevenson, Swanston Edition (i)", "Robert Louis Stevenson"),
    (30894, "The Works of Robert Louis Stevenson, Swanston Edition (j)", "Robert Louis Stevenson"),
    (30643, "The Works of Robert Louis Stevenson, Swanston Edition (k)", "Robert Louis Stevenson"),
    (30729, "The Works of Robert Louis Stevenson, Swanston Edition (l)", "Robert Louis Stevenson"),
    (30744, "The Works of Robert Louis Stevenson, Swanston Edition (m)", "Robert Louis Stevenson"),
    (31557, "The Works of Robert Louis Stevenson, Swanston Edition (n)", "Robert Louis Stevenson"),
    (30870, "The Works of Robert Louis Stevenson, Swanston Edition (o)", "Robert Louis Stevenson"),
    (30650, "The Works of Robert Louis Stevenson, Swanston Edition (p)", "Robert Louis Stevenson"),
    (30807, "The Works of Robert Louis Stevenson, Swanston Edition (q)", "Robert Louis Stevenson"),
    (31484, "The Works of Robert Louis Stevenson, Swanston Edition (r)", "Robert Louis Stevenson"),
    (31916, "The Works of Robert Louis Stevenson, Swanston Edition (s)", "Robert Louis Stevenson"),
    (30939, "The Works of Robert Louis Stevenson, Swanston Edition (t)", "Robert Louis Stevenson"),
    (30954, "The Works of Robert Louis Stevenson, Swanston Edition, Vol. 13", "Robert Louis Stevenson"),
    (31037, "The Works of Robert Louis Stevenson, Swanston Edition, Vol. 19", "Robert Louis Stevenson"),
    (42500, "The Maine Woods", "Henry David Thoreau"),
    (9846, "Excursions", "Henry David Thoreau"),
    (70123, "A Yankee in Canada, with Anti-Slavery and Reform Papers", "Henry David Thoreau"),
]

BOOKS_DIR = Path("data") / "motivation" / "books"


def load_env(path: str = ".env") -> None:
    env_file = Path(path)
    if not env_file.exists():
        return
    for line in env_file.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, _, value = line.partition("=")
            os.environ.setdefault(key.strip(), value.strip())


def strip_gutenberg(text: str) -> str:
    """Drop the Gutenberg license header and footer, keep the work itself."""
    start = text.find("*** START OF")
    if start != -1:
        start = text.find("\n", start) + 1
    else:
        start = 0
    end = text.find("*** END OF")
    if end == -1:
        end = len(text)
    return text[start:end].strip()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", default="", help="comma-separated Gutenberg ids")
    parser.add_argument("--no-ingest", action="store_true")
    parser.add_argument("--api", default=os.environ.get("SMG_API", "http://localhost:8080"))
    args = parser.parse_args()

    load_env()
    only = {int(x) for x in args.only.split(",") if x.strip()}
    books = [b for b in BOOKS if not only or b[0] in only]
    BOOKS_DIR.mkdir(parents=True, exist_ok=True)

    dl = httpx.Client(timeout=60, follow_redirects=True)
    prepared: list[tuple[int, str, str, str]] = []
    for gid, title, author in books:
        local = BOOKS_DIR / f"{gid}.txt"
        if local.exists():
            body = local.read_text(encoding="utf-8")
        else:
            url = f"https://www.gutenberg.org/cache/epub/{gid}/pg{gid}.txt"
            resp = dl.get(url)
            resp.raise_for_status()
            body = strip_gutenberg(resp.text)
            local.write_text(body, encoding="utf-8")
        print(f"{gid} {author} - {title}: {len(body):,} chars", flush=True)
        prepared.append((gid, title, author, body))

    if args.no_ingest:
        print(f"prepared {len(prepared)} books (no ingest)")
        return 0

    token = os.environ.get("ROOT_TOKEN")
    if not token:
        print("ROOT_TOKEN not set", file=sys.stderr)
        return 1
    api = httpx.Client(
        base_url=args.api,
        headers={"Authorization": f"Bearer {token}", "x-caller": "ingest_gutenberg"},
        timeout=1800,
    )

    # the API caps a single document at 1,000,000 chars (a deliberate bound);
    # split longer books on paragraph breaks into parts under that limit, each
    # ingested as its own document so nothing is silently truncated
    limit = 900_000

    def split_parts(text: str) -> list[str]:
        if len(text) <= limit:
            return [text]
        parts: list[str] = []
        buf = ""
        for para in text.split("\n\n"):
            if buf and len(buf) + len(para) + 2 > limit:
                parts.append(buf)
                buf = ""
            buf += para + "\n\n"
        if buf.strip():
            parts.append(buf)
        return parts

    total_chunks = 0
    for gid, title, author, body in prepared:
        parts = split_parts(body)
        for pi, part in enumerate(parts):
            suffix = f" (part {pi + 1}/{len(parts)})" if len(parts) > 1 else ""
            eid = f"gutenberg:{gid}" if len(parts) == 1 else f"gutenberg:{gid}-p{pi}"
            doc = {
                "filename": f"motivation/books/{author} - {title}{suffix}.txt",
                "content": part,
                "topic": "motivation",
                "external_id": eid,
            }
            r = post_with_retry(api, "/ingest", doc)
            r.raise_for_status()
            j = r.json()
            total_chunks += j.get("chunks", 0)
            flag = " (unchanged)" if j.get("unchanged") else ""
            print(f"  ingested {eid}: {j.get('chunks', 0)} chunks{flag}", flush=True)

    print(f"done: {len(prepared)} books, {total_chunks} chunks")
    return 0


if __name__ == "__main__":
    sys.exit(main())
