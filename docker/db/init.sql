-- Schema and seed data. Contains no accounts, no card data and no secrets:
-- accounts.sh creates the database user and the first admin from the environment.
-- Runs in the database named by MARIADB_DATABASE.

SET NAMES utf8mb4;

CREATE TABLE `admin` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `username` varchar(50) NOT NULL,
  `password` varchar(255) NOT NULL COMMENT 'password_hash() output',
  `date` datetime NOT NULL DEFAULT current_timestamp(),
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_admin_username` (`username`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

CREATE TABLE `users` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `username` varchar(20) NOT NULL,
  `email` varchar(55) NOT NULL,
  `password` varchar(255) NOT NULL COMMENT 'password_hash() output',
  `card_last4` varchar(4) NOT NULL DEFAULT '' COMMENT 'never the full number; CVC is never stored',
  `card_name` varchar(100) NOT NULL DEFAULT '',
  `exp_date` varchar(5) NOT NULL DEFAULT '',
  `img` varchar(255) NOT NULL DEFAULT '' COMMENT 'file name in useruploads/',
  `date` datetime NOT NULL DEFAULT current_timestamp(),
  `last_edit` datetime NOT NULL DEFAULT current_timestamp(),
  `last_login` datetime NOT NULL DEFAULT current_timestamp(),
  `logout` datetime NOT NULL DEFAULT current_timestamp(),
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_users_username` (`username`),
  UNIQUE KEY `uq_users_email` (`email`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

CREATE TABLE `games` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `name` varchar(100) NOT NULL,
  `price` int(11) NOT NULL,
  `img` varchar(255) NOT NULL DEFAULT '' COMMENT 'file name in uploads/',
  `link` varchar(150) NOT NULL,
  `quantity` int(11) NOT NULL,
  `date` datetime NOT NULL DEFAULT current_timestamp(),
  PRIMARY KEY (`id`),
  CONSTRAINT `ck_games_price` CHECK (`price` >= 0),
  CONSTRAINT `ck_games_quantity` CHECK (`quantity` >= 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

-- One row per copy sold. A row whose status is 'Beklemede' or 'Gönderildi' holds
-- one unit of games.quantity; includes/shop.php keeps the two in step.
CREATE TABLE `orders` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `user_id` int(11) NOT NULL,
  `username` varchar(20) NOT NULL,
  `email` varchar(55) NOT NULL,
  `game_id` int(11) NOT NULL,
  `game_name` varchar(100) NOT NULL,
  `game_price` int(11) NOT NULL,
  `card_last4` varchar(4) NOT NULL,
  `card_name` varchar(100) NOT NULL,
  `exp_date` varchar(5) NOT NULL,
  `status` varchar(55) NOT NULL DEFAULT 'Beklemede',
  `quantity` int(11) NOT NULL DEFAULT 1,
  `date` datetime NOT NULL DEFAULT current_timestamp(),
  `last_edit` datetime NOT NULL DEFAULT current_timestamp(),
  PRIMARY KEY (`id`),
  KEY `ix_orders_user` (`user_id`),
  KEY `ix_orders_status` (`status`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

-- One review per customer and game. Deleting the customer or the game deletes it.
-- Only 'approved' reviews are public. includes/reviews.php sets the status: every
-- save by a customer goes back to 'pending', or to 'rejected' by the content filter.
CREATE TABLE `reviews` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `game_id` int(11) NOT NULL,
  `user_id` int(11) NOT NULL,
  `rating` tinyint(1) unsigned NOT NULL,
  `comment` text NOT NULL COMMENT 'plain text, up to 1000 characters; escaped on output',
  `status` enum('pending','approved','rejected') NOT NULL DEFAULT 'pending',
  `moderation_reason` varchar(64) DEFAULT NULL COMMENT 'why it is rejected: auto_filter or admin_rejected',
  `created_at` datetime NOT NULL DEFAULT current_timestamp(),
  `updated_at` datetime NOT NULL DEFAULT current_timestamp(),
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_reviews_game_user` (`game_id`, `user_id`),
  KEY `ix_reviews_user` (`user_id`),
  KEY `ix_reviews_game_status` (`game_id`, `status`),
  CONSTRAINT `ck_reviews_rating` CHECK (`rating` BETWEEN 1 AND 5),
  CONSTRAINT `fk_reviews_game` FOREIGN KEY (`game_id`) REFERENCES `games` (`id`) ON DELETE CASCADE,
  CONSTRAINT `fk_reviews_user` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

CREATE TABLE `contacts` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `name` varchar(55) NOT NULL,
  `email` varchar(55) NOT NULL,
  `message` varchar(500) NOT NULL,
  `date` datetime NOT NULL DEFAULT current_timestamp(),
  PRIMARY KEY (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

-- Failed logins, for rate limiting. `username` uses the same collation as
-- users.username, so case and accent variants share one counter.
CREATE TABLE `login_attempts` (
  `id` bigint(20) NOT NULL AUTO_INCREMENT,
  `scope` varchar(5) NOT NULL,
  `username` varchar(50) NOT NULL,
  `ip` varchar(45) NOT NULL,
  `attempted_at` datetime NOT NULL DEFAULT current_timestamp(),
  PRIMARY KEY (`id`),
  KEY `ix_attempts_ip` (`scope`, `ip`, `attempted_at`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

INSERT INTO `games` (`id`, `name`, `price`, `img`, `link`, `quantity`) VALUES
(91, 'Dishonored - Definitive Edition', 179, '1.jpeg', 'dishonored.php', 97),
(92, 'Dishonored 2', 259, '64631c9b3d538.jpeg', 'dishonored2.php', 97),
(93, 'Dishonored: Death of the Outsider', 259, '645945e55b68c.jpg', 'dishonored_death-of-the-outsider.php', 95),
(94, 'Prey', 259, '3.jpeg', 'prey.php', 100),
(95, 'Deathloop', 539, '5.jpg', 'deathloop.php', 99),
(96, 'Doom', 179, '645945fd97cda.jpg', 'doom.php', 100);
