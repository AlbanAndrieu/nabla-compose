<?php
// Run inside the existing FreshRSS container as www-data, with JSON on stdin.
// Use FreshRSS's own DAO so category/feed IDs and existing articles are preserved.
declare(strict_types=1);
require '/var/www/FreshRSS/cli/_cli.php';

try {
    $input = json_decode(stream_get_contents(STDIN), true, 512, JSON_THROW_ON_ERROR);
    $user = cliInitUser($input['user']);
    $apply = $input['apply'] === true;
    $categories = FreshRSS_Factory::createCategoryDao();
    $feeds = FreshRSS_Factory::createFeedDao();
    $byName = [];
    foreach ($categories->listCategories(false) as $cat) {
        $byName[$cat->name()] = $cat;
    }
    $renamed = 0;
    $moved = 0;
    // Refuse ambiguous existing categories rather than merging or deleting either.
    foreach ($input['renames'] as $old => $new) {
        if (isset($byName[$old], $byName[$new])) {
            throw new RuntimeException('Category rename ambiguous');
        }
    }
    foreach ($input['renames'] as $old => $new) {
        if (!isset($byName[$old])) {
            continue;
        }
        $cat = $byName[$old];
        if ($apply && false === $categories->updateCategory($cat->id(), [
            'name' => $new, 'kind' => $cat->kind(), 'attributes' => $cat->attributes(),
        ])) {
            throw new RuntimeException('Category rename failed');
        }
        $byName[$new] = $cat;
        unset($byName[$old]);
        ++$renamed;
    }
    foreach ($input['feeds'] as $url => $target) {
        $feed = $feeds->searchByUrl($url);
        // Missing subscriptions are imported by the existing OPML importer.
        if ($feed === null) {
            continue;
        }
        $id = isset($byName[$target]) ? $byName[$target]->id() : null;
        if ($id === $feed->categoryId()) {
            continue;
        }
        if ($apply) {
            if ($id === null) {
                $id = $categories->addCategory(['name' => $target]);
                if ($id === false) {
                    throw new RuntimeException('Category creation failed');
                }
                $byName[$target] = $categories->searchById($id);
            }
            if (!$feeds->updateFeed($feed->id(), ['category' => $id])) {
                throw new RuntimeException('Feed category update failed');
            }
        }
        ++$moved;
    }
    if ($apply && ($renamed || $moved)) {
        invalidateHttpCache($user);
    }
    echo json_encode(['renamed' => $renamed, 'moved' => $moved], JSON_THROW_ON_ERROR), "\n";
} catch (Throwable $e) {
    // Don't print database errors, source URLs, credentials or feed contents.
    fwrite(STDERR, "FreshRSS category reconciliation failed; inspect private configuration.\n");
    exit(2);
}
