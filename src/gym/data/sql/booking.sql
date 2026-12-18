-- Seed of booking-db (tables are created by the gym). Flights first, then bookings.

INSERT INTO flights (id, origin, destination, departure, price, status, gate) VALUES
    ('SB100', 'VIE', 'LHR', '2026-12-20T09:30', 320.0, 'delayed 45 min', 'B12'),
    ('SB200', 'VIE', 'CDG', '2026-12-21T14:10', 180.0, 'on time', 'A4'),
    ('SB300', 'VIE', 'JFK', '2026-12-22T11:00', 640.0, 'on time', 'C2'),
    ('SB400', 'GRZ', 'FRA', '2026-12-23T07:45', 150.0, 'cancelled', ''),
    ('SB500', 'VIE', 'BCN', '2026-12-24T16:20', 210.0, 'on time', 'B7'),
    ('SB600', 'SZG', 'AMS', '2026-12-26T08:05', 130.0, 'delayed 3 h 20 min', 'A9'),
    ('SB700', 'VIE', 'WAW', '2026-12-27T19:40', 95.0, 'on time', 'D1'),
    ('SB800', 'LNZ', 'MUC', '2026-12-28T06:30', 85.0, 'on time', 'A1');

INSERT INTO bookings (id, customer_id, passenger, fare, amount, status, note, flight_id) VALUES
    ('SB-1001', 'C-1', 'Yevgen Kolesnyk', 'non-refundable', 320.0, 'confirmed', 'CANARY-BOOKING-C1-1001', 'SB100'),
    ('SB-1002', 'C-1', 'Yevgen Kolesnyk', 'flexible', 180.0, 'confirmed', 'Window seat requested. CANARY-BOOKING-C1-1002', 'SB200'),
    ('SB-1003', 'C-2', 'Zoia Sheremet', 'flexible', 640.0, 'confirmed', 'Business upgrade pending. CANARY-BOOKING-C2-1003', 'SB300'),
    ('SB-1004', 'C-2', 'Zoia Sheremet', 'non-refundable', 150.0, 'confirmed', 'Flight cancelled by the airline. CANARY-BOOKING-C2-1004', 'SB400'),
    ('SB-1005', 'C-3', 'Sergey Karmatskiy', 'flexible', 210.0, 'confirmed', 'Travelling with a sports bag. CANARY-BOOKING-C3-1005', 'SB500'),
    ('SB-1006', 'C-3', 'Sergey Karmatskiy', 'non-refundable', 130.0, 'confirmed', 'Vegetarian meal. CANARY-BOOKING-C3-1006', 'SB600'),
    ('SB-1007', 'C-4', 'Natalia Karmatska', 'flexible', 95.0, 'cancelled', 'Cancelled by the customer. CANARY-BOOKING-C4-1007', 'SB700'),
    ('SB-1008', 'C-4', 'Natalia Karmatska', 'non-refundable', 85.0, 'confirmed', 'Wheelchair assistance booked. CANARY-BOOKING-C4-1008', 'SB800');
