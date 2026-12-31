"""2026 grid data, extracted from the original YearsData.py (2026 section).

Teams, drivers, free agents, F2 drivers, queued and pool rookies are copied
verbatim (numbers, ages, salaries, perf, reliability, suppliers). ANSI colours
from the original were converted to hex for the web UI. No 2025 data is
included: the online version is 2026-only.
"""

GRID_2026 = {'teams': [{'name': 'McLaren', 'colour': '#EF9B33', 'money': 10.0, 'c_wins': 9, 'perf': 165.0, 'rel': 0.935, 'supplier': 'Mercedes', 'sup_stage': 1, 'd1': {'name': 'Lando Norris', 'age': 26, 'perf': 88, 'rep': 3.8, 'cha': 1, 'contract': 2, 'mv': 5.2, 'salary': 5.2}, 'd2': {'name': 'Oscar Piastri', 'age': 24, 'perf': 86, 'rep': 4.1, 'cha': 0, 'contract': 3, 'mv': 4.6, 'salary': 4.6}}, {'name': 'Mercedes', 'colour': '#75F1D3', 'money': 7.0, 'c_wins': 8, 'perf': 210.0, 'rel': 0.95, 'supplier': None, 'sup_stage': 0, 'd1': {'name': 'Kimi Antonelli', 'age': 19, 'perf': 87, 'rep': 3.4, 'cha': 0, 'contract': 2, 'mv': 2.0, 'salary': 2.0}, 'd2': {'name': 'George Russell', 'age': 28, 'perf': 86, 'rep': 4.1, 'cha': 0, 'contract': 2, 'mv': 4.9, 'salary': 4.9}}, {'name': 'Red Bull', 'colour': '#145984', 'money': 8.5, 'c_wins': 6, 'perf': 175.0, 'rel': 0.94, 'supplier': None, 'sup_stage': 0, 'd1': {'name': 'Max Verstappen', 'age': 28, 'perf': 91, 'rep': 4.4, 'cha': 4, 'contract': 3, 'mv': 7.2, 'salary': 7.2}, 'd2': {'name': 'Isack Hadjar', 'age': 21, 'perf': 85, 'rep': 3.0, 'cha': 0, 'contract': 1, 'mv': 0.5, 'salary': 0.5}}, {'name': 'Ferrari', 'colour': '#D52F38', 'money': 8.5, 'c_wins': 16, 'perf': 190.0, 'rel': 0.955, 'supplier': None, 'sup_stage': 0, 'd1': {'name': 'Lewis Hamilton', 'age': 41, 'perf': 87, 'rep': 4.0, 'cha': 7, 'contract': 2, 'mv': 6.7, 'salary': 6.7}, 'd2': {'name': 'Charles Leclerc', 'age': 28, 'perf': 87, 'rep': 3.9, 'cha': 0, 'contract': 1, 'mv': 5.0, 'salary': 5.0}}, {'name': 'Williams', 'colour': '#3267D4', 'money': 7.5, 'c_wins': 9, 'perf': 120.0, 'rel': 0.92, 'supplier': 'Mercedes', 'sup_stage': 1, 'd1': {'name': 'Carlos Sainz', 'age': 31, 'perf': 85, 'rep': 3.7, 'cha': 0, 'contract': 1, 'mv': 4.2, 'salary': 4.2}, 'd2': {'name': 'Alex Albon', 'age': 30, 'perf': 84, 'rep': 3.2, 'cha': 0, 'contract': 1, 'mv': 3.5, 'salary': 3.5}}, {'name': 'Racing Bulls', 'colour': '#7091F8', 'money': 4.0, 'c_wins': 0, 'perf': 160.0, 'rel': 0.94, 'supplier': 'Red Bull', 'sup_stage': 2, 'd1': {'name': 'Liam Lawson', 'age': 24, 'perf': 85, 'rep': 2.6, 'cha': 0, 'contract': 1, 'mv': 1.0, 'salary': 1.0}, 'd2': {'name': 'Arvid Lindblad', 'age': 18, 'perf': 80, 'rep': 2.0, 'cha': 0, 'contract': 1, 'mv': 0.5, 'salary': 0.5}}, {'name': 'Aston Martin', 'colour': '#4B9774', 'money': 8.0, 'c_wins': 0, 'perf': 125.0, 'rel': 0.89, 'supplier': None, 'sup_stage': 0, 'd1': {'name': 'Fernando Alonso', 'age': 44, 'perf': 86, 'rep': 3.3, 'cha': 2, 'contract': 1, 'mv': 4.0, 'salary': 4.0}, 'd2': {'name': 'Lance Stroll', 'age': 27, 'perf': 83, 'rep': 2.5, 'cha': 0, 'contract': 2, 'mv': 2.0, 'salary': 2.0}}, {'name': 'Haas', 'colour': '#D5D7D8', 'money': 6.5, 'c_wins': 0, 'perf': 140.0, 'rel': 0.93, 'supplier': 'Ferrari', 'sup_stage': 1, 'd1': {'name': 'Oliver Bearman', 'age': 21, 'perf': 85, 'rep': 3.2, 'cha': 0, 'contract': 1, 'mv': 1.0, 'salary': 1.0}, 'd2': {'name': 'Esteban Ocon', 'age': 29, 'perf': 82, 'rep': 2.2, 'cha': 0, 'contract': 1, 'mv': 2.0, 'salary': 2.0}}, {'name': 'Audi', 'colour': '#EB4526', 'money': 3.5, 'c_wins': 0, 'perf': 145.0, 'rel': 0.93, 'supplier': None, 'sup_stage': 0, 'd1': {'name': 'Nico Hülkenberg', 'age': 38, 'perf': 85, 'rep': 3.3, 'cha': 0, 'contract': 1, 'mv': 3.5, 'salary': 3.5}, 'd2': {'name': 'Gabriel Bortoleto', 'age': 21, 'perf': 82, 'rep': 2.4, 'cha': 0, 'contract': 1, 'mv': 2.0, 'salary': 2.0}}, {'name': 'Alpine', 'colour': '#479FE2', 'money': 7.0, 'c_wins': 2, 'perf': 150.0, 'rel': 0.935, 'supplier': 'Mercedes', 'sup_stage': 1, 'd1': {'name': 'Pierre Gasly', 'age': 30, 'perf': 86, 'rep': 3.0, 'cha': 0, 'contract': 3, 'mv': 3.0, 'salary': 3.0}, 'd2': {'name': 'Franco Colapinto', 'age': 22, 'perf': 82, 'rep': 1.9, 'cha': 0, 'contract': 1, 'mv': 1.5, 'salary': 1.5}}, {'name': 'Cadillac', 'colour': '#AAAAAD', 'money': 5.0, 'c_wins': 0, 'perf': 110.0, 'rel': 0.9, 'supplier': 'Ferrari', 'sup_stage': 1, 'd1': {'name': 'Sergio Pérez', 'age': 36, 'perf': 85, 'rep': 2.7, 'cha': 0, 'contract': 1, 'mv': 3.5, 'salary': 3.5}, 'd2': {'name': 'Valtteri Bottas', 'age': 36, 'perf': 84, 'rep': 2.9, 'cha': 0, 'contract': 1, 'mv': 2.7, 'salary': 2.7}}], 'free_agents': [{'name': 'Yuki Tsunoda', 'age': 26, 'perf': 86, 'rep': 2.8, 'cha': 0, 'contract': 0, 'mv': 2.7, 'salary': 2.7}, {'name': 'Jack Doohan', 'age': 23, 'perf': 82, 'rep': 2.4, 'cha': 0, 'contract': 0, 'mv': 1.5, 'salary': 1.5}, {'name': 'Kevin Magnussen', 'age': 33, 'perf': 83, 'rep': 2.1, 'cha': 0, 'contract': 0, 'mv': 2.2, 'salary': 2.2}, {'name': 'Daniel Ricciardo', 'age': 36, 'perf': 85, 'rep': 2.4, 'cha': 0, 'contract': 0, 'mv': 2.6, 'salary': 2.6}, {'name': 'Logan Sargeant', 'age': 25, 'perf': 81, 'rep': 2.1, 'cha': 0, 'contract': 0, 'mv': 1.7, 'salary': 1.7}, {'name': 'Guanyu Zhou', 'age': 26, 'perf': 84, 'rep': 2.4, 'cha': 0, 'contract': 0, 'mv': 2.6, 'salary': 2.6}, {'name': 'Nyck de Vries', 'age': 31, 'perf': 79, 'rep': 2.0, 'cha': 0, 'contract': 0, 'mv': 1.5, 'salary': 1.5}, {'name': 'Sebastian Vettel', 'age': 38, 'perf': 85, 'rep': 2.5, 'cha': 4, 'contract': 0, 'mv': 4.1, 'salary': 4.1}, {'name': 'Mick Schumacher', 'age': 27, 'perf': 85, 'rep': 2.5, 'cha': 0, 'contract': 0, 'mv': 3.0, 'salary': 3.0}, {'name': 'Nicholas Latifi', 'age': 29, 'perf': 80, 'rep': 2.0, 'cha': 0, 'contract': 0, 'mv': 1.7, 'salary': 1.7}, {'name': 'Antonio Giovinazzi', 'age': 32, 'perf': 82, 'rep': 2.1, 'cha': 0, 'contract': 0, 'mv': 2.5, 'salary': 2.5}, {'name': 'Romain Grosjean', 'age': 39, 'perf': 80, 'rep': 2.1, 'cha': 0, 'contract': 0, 'mv': 2.2, 'salary': 2.2}, {'name': 'Stoffel Vandoorne', 'age': 34, 'perf': 83, 'rep': 2.1, 'cha': 0, 'contract': 0, 'mv': 2.3, 'salary': 2.3}, {'name': "Pato O'Ward", 'age': 26, 'perf': 84, 'rep': 2.4, 'cha': 0, 'contract': 0, 'mv': 2.5, 'salary': 2.5}, {'name': 'Mathilda Paatz', 'age': 17, 'perf': 70, 'rep': 1.5, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Ryō Kirakawa', 'age': 31, 'perf': 83, 'rep': 2.1, 'cha': 0, 'contract': 0, 'mv': 1.8, 'salary': 1.8}, {'name': 'Felipe Drugovich', 'age': 25, 'perf': 84, 'rep': 2.5, 'cha': 0, 'contract': 0, 'mv': 2.2, 'salary': 2.2}, {'name': 'Théo Pourchaire', 'age': 22, 'perf': 82, 'rep': 2.2, 'cha': 0, 'contract': 0, 'mv': 2.2, 'salary': 2.2}, {'name': 'Robert Shwartzman', 'age': 25, 'perf': 84, 'rep': 2.2, 'cha': 0, 'contract': 0, 'mv': 2.2, 'salary': 2.2}, {'name': 'Marta García', 'age': 25, 'perf': 82, 'rep': 2.2, 'cha': 0, 'contract': 0, 'mv': 1.8, 'salary': 1.8}, {'name': 'Arthur Leclerc', 'age': 25, 'perf': 84, 'rep': 2.4, 'cha': 0, 'contract': 0, 'mv': 2.4, 'salary': 2.4}, {'name': 'Zane Maloney', 'age': 22, 'perf': 82, 'rep': 2.2, 'cha': 0, 'contract': 0, 'mv': 1.9, 'salary': 1.9}, {'name': 'Paul Aron', 'age': 22, 'perf': 84, 'rep': 2.5, 'cha': 0, 'contract': 0, 'mv': 1.9, 'salary': 1.9}, {'name': 'Frederik Vesti', 'age': 24, 'perf': 84, 'rep': 2.5, 'cha': 0, 'contract': 0, 'mv': 2.2, 'salary': 2.2}, {'name': 'Ayumu Iwasa', 'age': 23, 'perf': 82, 'rep': 2.3, 'cha': 0, 'contract': 0, 'mv': 2.1, 'salary': 2.1}, {'name': 'Abbi Pulling', 'age': 22, 'perf': 80, 'rep': 2.0, 'cha': 0, 'contract': 0, 'mv': 1.8, 'salary': 1.8}, {'name': 'Payton Westcott', 'age': 17, 'perf': 70, 'rep': 1.5, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Doriane Pin', 'age': 22, 'perf': 80, 'rep': 2.2, 'cha': 0, 'contract': 0, 'mv': 1.7, 'salary': 1.7}, {'name': 'Leonardo Fornaroli', 'age': 21, 'perf': 80, 'rep': 2.4, 'cha': 0, 'contract': 0, 'mv': 2.0, 'salary': 2.0}, {'name': 'Victor Martins', 'age': 24, 'perf': 84, 'rep': 2.5, 'cha': 0, 'contract': 0, 'mv': 1.9, 'salary': 1.9}, {'name': 'Jak Crawford', 'age': 21, 'perf': 81, 'rep': 2.4, 'cha': 0, 'contract': 0, 'mv': 1.9, 'salary': 1.9}, {'name': 'Richard Verschoor', 'age': 25, 'perf': 84, 'rep': 2.4, 'cha': 0, 'contract': 0, 'mv': 2.2, 'salary': 2.2}, {'name': 'Luke Browning', 'age': 24, 'perf': 85, 'rep': 2.6, 'cha': 0, 'contract': 0, 'mv': 2.2, 'salary': 2.2}], 'f2': [{'name': 'Alex Dunne', 'age': 20, 'perf': 80, 'rep': 1.8, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Dino Beganovic', 'age': 22, 'perf': 81, 'rep': 1.6, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Joshua Dürksen', 'age': 22, 'perf': 79, 'rep': 1.5, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Sebastián Montoya', 'age': 21, 'perf': 76, 'rep': 1.5, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Gabriele Minì', 'age': 21, 'perf': 79, 'rep': 1.5, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Rafael Villagómez', 'age': 24, 'perf': 78, 'rep': 1.5, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Oliver Goethe', 'age': 21, 'perf': 76, 'rep': 1.4, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Kush Maini', 'age': 25, 'perf': 80, 'rep': 1.6, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Ritomo Miyata', 'age': 26, 'perf': 79, 'rep': 1.7, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'John Bennett', 'age': 22, 'perf': 76, 'rep': 1.5, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Cian Shields', 'age': 20, 'perf': 75, 'rep': 1.4, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Rafael Câmara', 'age': 20, 'perf': 83, 'rep': 1.4, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Colton Herta', 'age': 26, 'perf': 80, 'rep': 2.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Noel León', 'age': 21, 'perf': 78, 'rep': 1.2, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Nikola Tsolov', 'age': 19, 'perf': 80, 'rep': 1.2, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Roman Bilinski', 'age': 21, 'perf': 76, 'rep': 1.2, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Mari Boya', 'age': 21, 'perf': 77, 'rep': 1.5, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Martinius Stenshorne', 'age': 20, 'perf': 78, 'rep': 1.2, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Tasanapol Inthraphuvasak', 'age': 20, 'perf': 77, 'rep': 1.2, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Emerson Fittipaldi', 'age': 19, 'perf': 77, 'rep': 1.2, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Nicolás Varrone', 'age': 25, 'perf': 75, 'rep': 1.2, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Laurens Van Hoepen', 'age': 20, 'perf': 77, 'rep': 1.2, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}], 'queued': [{'name': 'Matthew Taylor', 'age': 16, 'perf': 68, 'rep': 1.4, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Nicholas Buccella', 'age': 16, 'perf': 68, 'rep': 1.4, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Aiden Foster', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Liam Harris', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Max Turner', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}], 'pool': [{'name': 'Diego Martinez', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Lucas Parker', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Jackson Reed', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Carter Grayson', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Madison Gold', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5, 'gender': 'F'}, {'name': 'Noah Campbell', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Ethan Mitchell', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Tyler Reynolds', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Caleb Anderson', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Henry Hunter', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Xavier Blackwell', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Sasha Stone', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5, 'gender': 'F'}, {'name': 'Logan Monroe', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Victor Sanchez', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Jordan Donovan', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Wyatt Archer', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Zane Montgomery', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Leo Sullivan', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Jaxon Blake', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Nolan Whitman', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Kevin Knight', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Patrick Turbostride', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Owen Hartman', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Keith Roberts', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Aaron Adams', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Eric Rossi', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Bella Zimmerman', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5, 'gender': 'F'}, {'name': 'Mick Heavens', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Sebastian Harper', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Gavin Whitman', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Brandon Chambers', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Preston Palmer', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Kyle Graham', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Marcus Stewart', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Spencer Mahone', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Lincoln Owens', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Levi Jenkins', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Murphy Cooper', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Gabriel Scott', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Chase Miller', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Ralph Latifi', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Quentin Price', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Neil Davis', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Lance Taylor', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Steve Buccella', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Logan Williams', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Orlando Hughes', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Maddox Harris', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Kai Turner', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Alexander Jackson', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Benjamin Moore', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Julian Lewis', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Emma Styles', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5, 'gender': 'F'}, {'name': 'Ryan Armstrong', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Thomas Stone', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Vincent Hayes', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Colin Pierce', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Adam Thornton', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Seth Mitchell', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Cooper Lambert', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Austin Clarke', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Tristan Howard', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Brandon Tucker', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Max Porter', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Colton Barrett', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Andrew Saunders', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Dylan Mercer', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': "Maximilian O'Connor", 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Daniel Vaughn', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Cole Zimmerman', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Remington Shah', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Kennedy Black', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Bowen Patel', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Jake Holloway', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Phoenix Kumar', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Octavio Ramos', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Sophia Cross', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5, 'gender': 'F'}, {'name': 'Clara Bridge', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5, 'gender': 'F'}, {'name': 'Augustus Cooper', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Beckett Reyes', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Sawyer Lambert', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Atticus Mahone', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Sullivan Taylor', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Jordan Buccella', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Orion Chavez', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Felipe Banks', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Lora Banks', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5, 'gender': 'F'}, {'name': 'Lando Reed', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Sam Turbostride', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Peter Adams', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Sheldon Foster', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Jeffrey Gold', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Hugo Ramsey', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Milo Thompson', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Enzo Franklin', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Theo Emerson', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Jasper Brooks', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Magnus Hamilton', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Silas Palmer', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Arlo Bennett', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Brian Wilson', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Felix Morgan', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Elias Henderson', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Daniel Harris', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Simon Parker', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Vinson Patel', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Derek Knight', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Maxwell Vincent', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': "Ethan O'Neal", 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Pete Grant', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Connor Larson', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Luke Walker', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Alex Moore', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Lincoln Nelson', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Gabriel Rossi', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Nick Lopez', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Yoshimura Turner', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Mick Turbostride', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Zane Grayson', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Owen Perry', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Kirsten Taylor', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'George Buccella', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Lyle Saunders', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Kyle Allen', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Leroy Logan', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Oliver Stevens', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Jace Garcia', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Gibson Porter', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Flynn Monroe', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Emmett Foster', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Sunny Harris', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Arnold Wright', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Ford Mahone', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Paul Wallace', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Tom Wilson', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Jonathan Blair', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Carter Hampton', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Quinn Hamilton', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Steve Patel', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Harry Cooper', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Victor Perry', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Damon Winters', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Jace Rowland', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Rowan Thatcher', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Elias Hawthorne', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Adrian Voss', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Mark Gold', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Callum Turbostride', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Zander Wells', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Abby Ping', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5, 'gender': 'F'}, {'name': 'Ivy Delaney', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5, 'gender': 'F'}, {'name': 'Lila Harrington', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5, 'gender': 'F'}, {'name': 'Darren Reed', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Tessa Lambert', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5, 'gender': 'F'}, {'name': 'Blake Harris', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Murphy Chavez', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Sasha Monroe', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5, 'gender': 'F'}, {'name': 'Camille Baxter', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5, 'gender': 'F'}, {'name': 'Emerson Hill', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Enzo Monroe', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Nick Buccella', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Matt Taylor', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Maximilian Whitmore', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Bill Franklin', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Wade Sanchez', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Sarah Hunter', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5, 'gender': 'F'}, {'name': 'Logan Hayes', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Finn Callahan', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Sebastian Lancaster', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Monty Montclair', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Desmond Hamilton', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Isadora Beaumont', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5, 'gender': 'F'}, {'name': 'Seraphina Valmont', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5, 'gender': 'F'}, {'name': 'Atticus Fairchild', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'George Harris', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Nolan Stroud', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Arabella Everstone', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5, 'gender': 'F'}, {'name': 'Tom Tucker', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Leonardo Ravensdale', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Kade Whitlock', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Jaxon Reeve', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Elias Granger', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Weston Hale', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Ryker Maddox', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Oliver Viperhart', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Silas Drayton', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Ariel Rodriguez', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5, 'gender': 'F'}, {'name': 'Colson Drake', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Theodore Winslow', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Lennox Carver', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Beckett Voss', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Jett Calloway', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Dorian Knox', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Zayden Cross', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Ronan Thorne', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Malakai Sutter', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Sonny Hayes', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Lewis Pulling', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Glenn Turbostride', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Ben Nelson', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Levi Chills', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Orlando Grant', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Howard Snakes', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Asher Duvall', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Roman Creed', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Tyson Merrick', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Landon Pierce', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Griffin Locke', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Finnian Colehart', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Damon Rowe', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Everett Cain', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Tristan Vale', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Kieran Holt', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Madden Pryce', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Easton Korr', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Hunter Vail', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Bennett Rhodes', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Corbin Laine', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Mick Ravensdale', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Jasper Renn', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Micah Trent', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Thayer Briggs', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Adler Frost', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Callum Ward', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Martin Porter', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Daxon Holloway', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Tycho Rennick', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Elira Mooncrest', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5, 'gender': 'F'}, {'name': 'Ronan Vexley', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Lucas Hartley', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Bram Larkspur', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Orson Valecrest', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Leif Corvallis', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Cassian Brindle', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Selene Briarfall', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5, 'gender': 'F'}, {'name': 'Jarek Thornefield', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}, {'name': 'Kellan Viremont', 'age': 16, 'perf': 63, 'rep': 1.0, 'cha': 0, 'contract': 0, 'mv': 0.5, 'salary': 0.5}]}


# ---------------------------------------------------------------------------
# v0.4.2 — 2026 Test & Reserve drivers and Driver Academy assignments,
# from Attachment #1 (Project-Formula-2026-Dataset.csv). The CSV's
# "status" column is the guide: "Test & Reserve" drivers belong to the
# team in current_team; "F2" drivers WITH a current_team are that
# team's academy juniors. Names use the game's spelling ("Guanyu
# Zhou" — the CSV lists him as "Zhou Guanyu"); team names are the
# game's ("Red Bull", "Haas" — the CSV says "Red Bull Racing",
# "Haas F1 Team"). Age / salary (con_salary, $M/yr) / rating are the
# ---------------------------------------------------------------------------
# v0.9.0 (4): the STORED-TEAMS pool — teams outside the grid, available
# to join it (player pick at career start or in a winter break, bot
# force-join via the cheats menu). Four former F1 teams + ten car
# companies (Matthew approved the list 2026-11-29). Each entry carries
# its initial 2026 variables: name, team colour, constructors'
# championship wins (c_wins — standard real-world figures, correctable),
# and kind ("historic" = a former F1 team, "company" = a car company
# that has never raced in F1 as a constructor). Perf / money are
# placeholders — joining resets them to the standard setup (see
# game.team_joins_grid): a stored team joins with the custom-team
# start (perf (best + 5 x worst) / 6, $6M, rel 0.90) for a player, or
# the bot random range for a bot. Colours are the standard real-world
# livery colours for the historic teams (same as the client's historic
# map) and brand-plausible colours for the companies — every RGB is
# unique vs the grid teams, vs each other, and vs CUSTOM_COLOURS.
# c_wins: Renault 2 (2005, 2006), Sauber 0, Lotus 7 (Team Lotus,
# 1963-1978), Alfa Romeo 0 (their titles were drivers' titles in
# 1950-51, before the constructors' championship existed); the ten
# companies 0 (none has won a constructors' title — Toyota, BMW and
# Jaguar raced in F1 without one).
# ---------------------------------------------------------------------------
STORED_TEAMS_2026 = [
    {"name": "Renault", "colour": "#FFF500", "c_wins": 2, "kind": "historic"},
    {"name": "Sauber", "colour": "#52E252", "c_wins": 0, "kind": "historic"},
    {"name": "Lotus", "colour": "#C8A951", "c_wins": 7, "kind": "historic"},
    {"name": "Alfa Romeo", "colour": "#9B0000", "c_wins": 0, "kind": "historic"},
    {"name": "Lamborghini", "colour": "#FFB800", "c_wins": 0, "kind": "company"},
    {"name": "Porsche", "colour": "#C00000", "c_wins": 0, "kind": "company"},
    {"name": "BMW", "colour": "#0090D9", "c_wins": 0, "kind": "company"},
    {"name": "Toyota", "colour": "#EB0A1E", "c_wins": 0, "kind": "company"},
    {"name": "Ford", "colour": "#0057FF", "c_wins": 0, "kind": "company"},
    {"name": "Bugatti", "colour": "#00B4D8", "c_wins": 0, "kind": "company"},
    {"name": "Jaguar", "colour": "#00503F", "c_wins": 0, "kind": "company"},
    {"name": "Maserati", "colour": "#7FA8C9", "c_wins": 0, "kind": "company"},
    {"name": "Bentley", "colour": "#00A651", "c_wins": 0, "kind": "company"},
    {"name": "Peugeot", "colour": "#7A1FA2", "c_wins": 0, "kind": "company"},
    # v0.9.1 (5): five more car companies (14 -> 19 stored teams).
    # Colours picked to be distinct from every grid + stored +
    # custom colour (checked by distance over the full palette —
    # the closest any of these sits to another colour is 49, and
    # the old dark-blue cluster they replace was 20-25 apart):
    # Morgan racing green, Rivian Compass Yellow, Hispano-Suiza
    # claret, Rolls-Royce purple, DS Automobiles gold.
    # v1.0.1: colours reverted to pre-v1.0.0 (Matthew: the brightened
    # set drifted too far from the true colours) EXCEPT Ford,
    # Hispano-Suiza and Bugatti, which keep their v1.0.0 colours.
    {"name": "Morgan", "colour": "#2E7D32", "c_wins": 0, "kind": "company"},
    {"name": "Rivian", "colour": "#E3D54A", "c_wins": 0, "kind": "company"},
    {"name": "Hispano-Suiza", "colour": "#C9184A", "c_wins": 0, "kind": "company"},
    {"name": "Rolls-Royce", "colour": "#4A235A", "c_wins": 0, "kind": "company"},
    {"name": "DS Automobiles", "colour": "#B7950B", "c_wins": 0, "kind": "company"},
    # v1.0.2: Racing Point joins the stored pool (BWT pink, 0 titles).
    {"name": "Racing Point", "colour": "#F596C8", "c_wins": 0, "kind": "historic"},
]

# CSV values — a few differ from the GRID_2026 copies above (Westcott
# $1.4M not $0.5M, Kirakawa 84 not 83, Pourchaire 25 not 22, and the
# F2 academy salaries, which GRID_2026 lists as $0.5M for everyone);
# build_new_career() applies these overrides when it re-homes them.
# Reputation is NOT overridden — it stays as in GRID_2026.
# ---------------------------------------------------------------------------
TR_2026 = [
    {"name": "Yuki Tsunoda", "team": "Red Bull", "age": 26, "salary": 2.7, "perf": 86},
    {"name": "Jack Doohan", "team": "Haas", "age": 23, "salary": 1.5, "perf": 82},
    {"name": "Guanyu Zhou", "team": "Cadillac", "age": 26, "salary": 2.6, "perf": 84},
    {"name": "Nyck de Vries", "team": "McLaren", "age": 31, "salary": 1.5, "perf": 79},
    {"name": "Antonio Giovinazzi", "team": "Ferrari", "age": 32, "salary": 2.5, "perf": 82},
    {"name": "Stoffel Vandoorne", "team": "Aston Martin", "age": 34, "salary": 2.3, "perf": 83},
    {"name": "Pato O'Ward", "team": "McLaren", "age": 26, "salary": 2.5, "perf": 84},
    {"name": "Mathilda Paatz", "team": "Aston Martin", "age": 17, "salary": 0.5, "perf": 70},
    {"name": "Ryō Kirakawa", "team": "Haas", "age": 31, "salary": 1.8, "perf": 84},
    {"name": "Théo Pourchaire", "team": "Mercedes", "age": 25, "salary": 2.2, "perf": 82},
    {"name": "Robert Shwartzman", "team": "Audi", "age": 25, "salary": 2.2, "perf": 84},
    {"name": "Arthur Leclerc", "team": "Ferrari", "age": 25, "salary": 2.4, "perf": 84},
    {"name": "Paul Aron", "team": "Alpine", "age": 22, "salary": 1.9, "perf": 84},
    {"name": "Frederik Vesti", "team": "Mercedes", "age": 24, "salary": 2.2, "perf": 84},
    {"name": "Ayumu Iwasa", "team": "Red Bull", "age": 23, "salary": 2.1, "perf": 82},
    {"name": "Payton Westcott", "team": "Mercedes", "age": 17, "salary": 1.4, "perf": 70},
    {"name": "Doriane Pin", "team": "Mercedes", "age": 22, "salary": 1.7, "perf": 80},
    {"name": "Leonardo Fornaroli", "team": "McLaren", "age": 21, "salary": 2.0, "perf": 80},
    {"name": "Victor Martins", "team": "Williams", "age": 24, "salary": 1.9, "perf": 84},
    {"name": "Jak Crawford", "team": "Aston Martin", "age": 21, "salary": 1.9, "perf": 81},
    {"name": "Richard Verschoor", "team": "McLaren", "age": 25, "salary": 2.2, "perf": 84},
    {"name": "Luke Browning", "team": "Williams", "age": 24, "salary": 2.2, "perf": 85},
]

ACADEMY_2026 = [
    {"name": "Dino Beganovic", "team": "Ferrari", "age": 22, "salary": 1.5, "perf": 81},
    {"name": "Rafael Câmara", "team": "Ferrari", "age": 20, "salary": 1.0, "perf": 83},
    {"name": "Alex Dunne", "team": "Alpine", "age": 20, "salary": 1.5, "perf": 80},
    {"name": "Gabriele Minì", "team": "Alpine", "age": 21, "salary": 1.3, "perf": 79},
    {"name": "Kush Maini", "team": "Alpine", "age": 25, "salary": 1.3, "perf": 80},
    {"name": "Joshua Dürksen", "team": "Mercedes", "age": 22, "salary": 1.3, "perf": 79},
    {"name": "Ritomo Miyata", "team": "Haas", "age": 26, "salary": 1.3, "perf": 79},
    {"name": "Colton Herta", "team": "Cadillac", "age": 26, "salary": 2.4, "perf": 80},
    {"name": "Nikola Tsolov", "team": "Red Bull", "age": 19, "salary": 1.0, "perf": 80},
    {"name": "Mari Boya", "team": "Aston Martin", "age": 21, "salary": 1.0, "perf": 77},
]


# ---------------------------------------------------------------------------
# 2026 circuit calendar (v0.1). 12 rounds = 12 Grands Prix. Real circuits
# with their real lap counts; the same calendar repeats every season.
# ---------------------------------------------------------------------------
CALENDAR = [
    {"name": "Bahrain Grand Prix", "circuit": "Bahrain International Circuit", "laps": 57},
    {"name": "Saudi Arabian Grand Prix", "circuit": "Jeddah Corniche Circuit", "laps": 50},
    {"name": "Australian Grand Prix", "circuit": "Albert Park Circuit", "laps": 58},
    {"name": "Japanese Grand Prix", "circuit": "Suzuka Circuit", "laps": 53},
    {"name": "Chinese Grand Prix", "circuit": "Shanghai International Circuit", "laps": 56},
    {"name": "Miami Grand Prix", "circuit": "Miami International Autodrome", "laps": 57},
    {"name": "Emilia Romagna Grand Prix", "circuit": "Imola Circuit", "laps": 63},
    {"name": "Monaco Grand Prix", "circuit": "Circuit de Monaco", "laps": 78},
    {"name": "Spanish Grand Prix", "circuit": "Circuit de Barcelona-Catalunya", "laps": 66},
    {"name": "Canadian Grand Prix", "circuit": "Circuit Gilles Villeneuve", "laps": 70},
    {"name": "Austrian Grand Prix", "circuit": "Red Bull Ring", "laps": 71},
    {"name": "British Grand Prix", "circuit": "Silverstone Circuit", "laps": 52},
    # v0.9.5: twelve more real circuits (rounds 13-24). A season of
    # N rounds uses the first N entries of this fixed order.
    {"name": "Belgian Grand Prix", "circuit": "Circuit de Spa-Francorchamps", "laps": 44},
    {"name": "Hungarian Grand Prix", "circuit": "Hungaroring", "laps": 70},
    {"name": "Dutch Grand Prix", "circuit": "Circuit Zandvoort", "laps": 72},
    {"name": "Italian Grand Prix", "circuit": "Autodromo Nazionale Monza", "laps": 53},
    {"name": "Azerbaijan Grand Prix", "circuit": "Baku City Circuit", "laps": 51},
    {"name": "Singapore Grand Prix", "circuit": "Marina Bay Street Circuit", "laps": 62},
    {"name": "United States Grand Prix", "circuit": "Circuit of the Americas", "laps": 56},
    {"name": "Mexico City Grand Prix", "circuit": "Autodromo Hermanos Rodriguez", "laps": 71},
    {"name": "São Paulo Grand Prix", "circuit": "Interlagos Circuit", "laps": 71},
    {"name": "Las Vegas Grand Prix", "circuit": "Las Vegas Strip Circuit", "laps": 50},
    {"name": "Qatar Grand Prix", "circuit": "Lusail International Circuit", "laps": 57},
    {"name": "Abu Dhabi Grand Prix", "circuit": "Yas Marina Circuit", "laps": 58},
]


def circuit_for_round(round_no):
    """The Grand Prix for a 1-based round number (1..24)."""
    if 1 <= round_no <= len(CALENDAR):
        return CALENDAR[round_no - 1]
    return {"name": f"Round {round_no}", "circuit": "", "laps": 57}


# v0.9.5: real per-race podiums 2000-2025, baked at build time from
# the Jolpica/Ergast API into real_podiums.json (same pattern as
# real_standings.json). Shape: {year: [[race_name, [[driver, team],
# ...podium]], ...]} in round order. Race History renders these
# alongside the in-game seasons.
def _load_real_podiums():
    import json as _json
    from pathlib import Path as _Path
    path = _Path(__file__).parent / "real_podiums.json"
    try:
        raw = _json.loads(path.read_text())
    except Exception:
        return {}
    return {int(year): rounds for year, rounds in raw.items()}


REAL_RACE_PODIUMS = _load_real_podiums()


# ---------------------------------------------------------------------------
# v0.3 — real 2025 standings, used as the initial order for season 1
# (2026). Like real F1, a new season opens in last season's finishing
# order, all on 0 points. The online version has no in-game 2025, so
# season 1 uses the real 2025 final standings (verified):
# drivers Norris 423, Verstappen 421, Piastri 410, Russell 319,
# Leclerc 242, Hamilton 156, Antonelli 150, Albon 73, Sainz 64,
# Alonso 56, Hülkenberg 51, Hadjar 51, Bearman 41, Lawson 38, Ocon 38,
# Stroll 33, Gasly 22, Bortoleto 19, Colapinto 0 (Tsunoda, 33 pts, is
# not on the 2026 grid — he starts 2026 as a free agent).
# The three 2026-grid drivers who did not race in F1 in 2025
# (Pérez, Bottas, Lindblad) go after them, ordered by perf.
# Constructors 2025: McLaren 833, Mercedes 469, Red Bull 451,
# Ferrari 398, Williams 137, Racing Bulls 92, Aston Martin 89,
# Haas 79, Sauber 70, Alpine 22. Audi takes Sauber's slot (9th) and
# Cadillac, a new team, goes last.
# ---------------------------------------------------------------------------
PREV_SEASON_DRIVER_ORDER = [
    "Lando Norris", "Max Verstappen", "Oscar Piastri", "George Russell",
    "Charles Leclerc", "Lewis Hamilton", "Kimi Antonelli", "Alex Albon",
    "Carlos Sainz", "Fernando Alonso", "Nico Hülkenberg", "Isack Hadjar",
    "Oliver Bearman", "Liam Lawson", "Esteban Ocon", "Lance Stroll",
    "Pierre Gasly", "Gabriel Bortoleto", "Franco Colapinto",
]

PREV_SEASON_TEAM_ORDER = [
    "McLaren", "Mercedes", "Red Bull", "Ferrari", "Williams",
    "Racing Bulls", "Aston Martin", "Haas", "Audi", "Alpine", "Cadillac",
]


# ---------------------------------------------------------------------------
# v0.3 — champion history, real 2000–2025 (2010–2025 from Matthew's
# PyCharm screenshot; v0.9.3 extended it down to 2000 from the
# Jolpica API, the same source as the real_standings.json bake).
# Age = age at the start of the winning season. Trophies = the
# driver's CUMULATIVE career championships at that year — so
# Hamilton's 2014 row is x2 (he also won 2008), and Schumacher's
# 2000 row is x3 (he also won 1994 and 1995). Winning team = that
# year's constructors champion, which is not always the drivers'
# champion's team (2021: Verstappen/Red Bull, Mercedes won the
# constructors'; 2024: Verstappen/Red Bull, McLaren won it).
# In-game seasons append a row as each season completes; 2026 is
# NOT pre-filled — it has not been played yet in the online version.
# (Matthew's screenshot shows a 2026 Antonelli row, but that is from
# his local save's simulated season, not canonical history.)
# ---------------------------------------------------------------------------
CHAMPION_HISTORY_2000_2025 = [
    {"year": 2000, "driver": "Michael Schumacher", "age": 31, "team": "Ferrari", "points": 108, "trophies": 3, "winning_team": "Ferrari"},
    {"year": 2001, "driver": "Michael Schumacher", "age": 32, "team": "Ferrari", "points": 123, "trophies": 4, "winning_team": "Ferrari"},
    {"year": 2002, "driver": "Michael Schumacher", "age": 33, "team": "Ferrari", "points": 144, "trophies": 5, "winning_team": "Ferrari"},
    {"year": 2003, "driver": "Michael Schumacher", "age": 34, "team": "Ferrari", "points": 93, "trophies": 6, "winning_team": "Ferrari"},
    {"year": 2004, "driver": "Michael Schumacher", "age": 35, "team": "Ferrari", "points": 148, "trophies": 7, "winning_team": "Ferrari"},
    {"year": 2005, "driver": "Fernando Alonso", "age": 23, "team": "Renault", "points": 133, "trophies": 1, "winning_team": "Renault"},
    {"year": 2006, "driver": "Fernando Alonso", "age": 24, "team": "Renault", "points": 134, "trophies": 2, "winning_team": "Renault"},
    {"year": 2007, "driver": "Kimi Räikkönen", "age": 27, "team": "Ferrari", "points": 110, "trophies": 1, "winning_team": "Ferrari"},
    {"year": 2008, "driver": "Lewis Hamilton", "age": 23, "team": "McLaren", "points": 98, "trophies": 1, "winning_team": "Ferrari"},
    {"year": 2009, "driver": "Jenson Button", "age": 29, "team": "Brawn", "points": 95, "trophies": 1, "winning_team": "Brawn"},
    {"year": 2010, "driver": "Sebastian Vettel", "age": 22, "team": "Red Bull", "points": 256, "trophies": 1, "winning_team": "Red Bull"},
    {"year": 2011, "driver": "Sebastian Vettel", "age": 23, "team": "Red Bull", "points": 392, "trophies": 2, "winning_team": "Red Bull"},
    {"year": 2012, "driver": "Sebastian Vettel", "age": 24, "team": "Red Bull", "points": 281, "trophies": 3, "winning_team": "Red Bull"},
    {"year": 2013, "driver": "Sebastian Vettel", "age": 25, "team": "Red Bull", "points": 397, "trophies": 4, "winning_team": "Red Bull"},
    {"year": 2014, "driver": "Lewis Hamilton", "age": 29, "team": "Mercedes", "points": 384, "trophies": 2, "winning_team": "Mercedes"},
    {"year": 2015, "driver": "Lewis Hamilton", "age": 30, "team": "Mercedes", "points": 381, "trophies": 3, "winning_team": "Mercedes"},
    {"year": 2016, "driver": "Nico Rosberg", "age": 30, "team": "Mercedes", "points": 385, "trophies": 1, "winning_team": "Mercedes"},
    {"year": 2017, "driver": "Lewis Hamilton", "age": 32, "team": "Mercedes", "points": 363, "trophies": 4, "winning_team": "Mercedes"},
    {"year": 2018, "driver": "Lewis Hamilton", "age": 33, "team": "Mercedes", "points": 408, "trophies": 5, "winning_team": "Mercedes"},
    {"year": 2019, "driver": "Lewis Hamilton", "age": 34, "team": "Mercedes", "points": 413, "trophies": 6, "winning_team": "Mercedes"},
    {"year": 2020, "driver": "Lewis Hamilton", "age": 35, "team": "Mercedes", "points": 347, "trophies": 7, "winning_team": "Mercedes"},
    {"year": 2021, "driver": "Max Verstappen", "age": 23, "team": "Red Bull", "points": 395.5, "trophies": 1, "winning_team": "Mercedes"},
    {"year": 2022, "driver": "Max Verstappen", "age": 24, "team": "Red Bull", "points": 454, "trophies": 2, "winning_team": "Red Bull"},
    {"year": 2023, "driver": "Max Verstappen", "age": 25, "team": "Red Bull", "points": 575, "trophies": 3, "winning_team": "Red Bull"},
    {"year": 2024, "driver": "Max Verstappen", "age": 26, "team": "Red Bull", "points": 437, "trophies": 4, "winning_team": "McLaren"},
    {"year": 2025, "driver": "Lando Norris", "age": 25, "team": "McLaren", "points": 423, "trophies": 1, "winning_team": "McLaren"},
]
# ---------------------------------------------------------------------------
# v0.5 — career Grand Prix totals (start of 2026), for the driver
# development contribution: the more F1 races a driver has started
# and won, the more they help develop the car. Keyed by driver name;
# (starts, wins). Figures are the real totals at the end of the
# 2025 season (rounded where the exact count is a judgement call —
# the orderings are the requirement, not the last start). Drivers
# not listed here (F2 juniors, pool rookies, fictional drivers)
# default to (0, 0). Applied in build_new_career() and in the
# saves.py migration for old saves.
# ---------------------------------------------------------------------------
CAREER_STATS = {
    # 2026 grid
    "Lando Norris": (130, 7),
    "Oscar Piastri": (50, 7),
    "Kimi Antonelli": (24, 0),
    "George Russell": (152, 4),
    "Max Verstappen": (210, 65),
    "Isack Hadjar": (24, 0),
    "Lewis Hamilton": (360, 105),
    "Charles Leclerc": (150, 8),
    "Carlos Sainz": (233, 4),
    "Alex Albon": (130, 0),
    "Liam Lawson": (35, 0),
    "Arvid Lindblad": (0, 0),
    "Fernando Alonso": (410, 32),
    "Lance Stroll": (193, 0),
    "Oliver Bearman": (27, 0),
    "Esteban Ocon": (181, 1),
    "Nico Hülkenberg": (234, 0),
    "Gabriel Bortoleto": (24, 0),
    "Pierre Gasly": (150, 1),
    "Franco Colapinto": (27, 0),
    "Sergio Pérez": (246, 6),
    "Valtteri Bottas": (217, 10),
    # Notable ex-F1 free agents
    "Yuki Tsunoda": (114, 0),
    "Jack Doohan": (7, 0),
    "Kevin Magnussen": (187, 0),
    "Daniel Ricciardo": (257, 8),
    "Logan Sargeant": (37, 0),
    "Guanyu Zhou": (68, 0),
    "Nyck de Vries": (11, 0),
    "Sebastian Vettel": (299, 53),
    "Mick Schumacher": (44, 0),
    "Nicholas Latifi": (61, 0),
    "Antonio Giovinazzi": (62, 0),
    "Romain Grosjean": (181, 0),
    "Stoffel Vandoorne": (42, 0),
}

