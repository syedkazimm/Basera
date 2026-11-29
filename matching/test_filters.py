"""US-11: filtering and sorting the ranked shortlist."""

from django.urls import reverse

from .test_matching import FAST_HASHERS, Base


@FAST_HASHERS
class FilterAndSortTests(Base):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.customer)
        self.url = reverse("match_profile", args=[self.profile.pk])
        # Score order for the Backyard profile: Neem 100, Jamun 90, Aloe 75.
        self.neem = self.species("Neem", price=800)
        self.jamun = self.species("Jamun", price=450, water_need="Low", setting="BOTH",
                                  ecological_role="Fruit feeds birds; gives shade.")
        self.aloe = self.species("Aloe", price=600, setting="INDOOR", water_need="Low", ecological_role="Feeds bees.")

    def get(self, **params):
        return self.client.get(self.url, params)

    def names(self, page):
        return [m.species.common_name for m in page.context["matches"]]

    def test_with_nothing_chosen_the_list_is_in_score_order(self):
        page = self.get()
        self.assertEqual(self.names(page), ["Neem", "Jamun", "Aloe"])
        self.assertContains(page, "3 native plants match your space")
        self.assertContains(page, "Ranked from best fit to weakest fit.")
        self.assertNotContains(page, "Active filters")

    def test_purpose_keeps_only_plants_with_that_purpose(self):
        self.assertEqual(self.names(self.get(purpose="FOOD")), ["Jamun"])
        self.assertEqual(self.names(self.get(purpose="SHADE_COOLING")), ["Neem", "Jamun"])

    def test_indoor_or_outdoor_also_keeps_plants_that_grow_in_both(self):
        self.assertEqual(self.names(self.get(setting="OUTDOOR")), ["Neem", "Jamun"])
        self.assertEqual(self.names(self.get(setting="INDOOR")), ["Jamun", "Aloe"])

    def test_maximum_price_includes_a_plant_at_exactly_that_price(self):
        self.assertEqual(self.names(self.get(max_price="600")), ["Jamun", "Aloe"])
        self.assertEqual(self.names(self.get(max_price="599.99")), ["Jamun"])

    def test_filters_work_together(self):
        self.assertEqual(self.names(self.get(purpose="SHADE_COOLING", setting="OUTDOOR", max_price="500")), ["Jamun"])

    def test_sorting_by_price_both_ways(self):
        self.assertEqual(self.names(self.get(sort="price_asc")), ["Jamun", "Aloe", "Neem"])
        page = self.get(sort="price_desc")
        self.assertEqual(self.names(page), ["Neem", "Aloe", "Jamun"])
        self.assertContains(page, "Sorted by price, high to low.")

    def test_plants_at_the_same_price_stay_in_score_order(self):
        self.species("Beri", price=800, water_need="Low")
        self.assertEqual(self.names(self.get(sort="price_desc"))[:2], ["Neem", "Beri"])

    def test_rank_and_score_do_not_change_when_filtered_or_sorted(self):
        page = self.get(sort="price_asc", setting="OUTDOOR")
        self.assertEqual([(m.species.common_name, m.rank, m.score) for m in page.context["matches"]],
                         [("Jamun", 2, 90), ("Neem", 1, 100)])
        self.assertContains(page, '<p class="bt-match__rank">#2</p>', html=True)

    def test_active_filters_show_a_count_and_removable_chips(self):
        page = self.get(purpose="SHADE_COOLING", setting="OUTDOOR", max_price="900", sort="price_asc")
        self.assertContains(page, "Showing 2 of 3 matches")
        chips = page.context["selection"].chips()
        self.assertEqual([c["label"] for c in chips], ["Shade & cooling", "Outdoor", "Up to Rs 900"])
        # removing one chip keeps the other choices, including the sort
        self.assertEqual(chips[1]["query"], "?purpose=SHADE_COOLING&max_price=900&sort=price_asc")
        self.assertContains(page, "Remove filter: Outdoor")
        self.assertContains(page, "Clear filters")

    def test_the_controls_keep_what_was_chosen(self):
        page = self.get(setting="INDOOR", max_price="700", sort="price_desc")
        self.assertContains(page, '<option value="INDOOR" selected>Indoor</option>', html=True)
        self.assertContains(page, '<option value="price_desc" selected>Price: high to low</option>', html=True)
        self.assertContains(page, 'value="700"')

    def test_clear_filters_links_to_the_full_list(self):
        page = self.get(setting="INDOOR")
        self.assertContains(page, f'class="bt-filters__clear" href="{self.url}"')

    def test_filters_that_leave_nothing_say_so_and_can_be_cleared(self):
        page = self.get(max_price="10")
        self.assertEqual(self.names(page), [])
        self.assertContains(page, "Showing 0 of 3 matches")
        self.assertContains(page, "No matches fit these filters")
        self.assertContains(page, "Clear filters")

    def test_a_price_that_is_not_valid_is_explained_and_ignored(self):
        for value in ("cheap", "-5", "0", "NaN"):
            with self.subTest(value=value):
                page = self.get(max_price=value, setting="OUTDOOR")
                self.assertEqual(page.status_code, 200)
                self.assertEqual(self.names(page), ["Neem", "Jamun"])  # the other filter still applies
                self.assertTrue(page.context["selection"].form.errors["max_price"])

    def test_unknown_values_in_the_address_are_ignored(self):
        page = self.get(purpose="x", setting="y", sort="z")
        self.assertEqual(self.names(page), ["Neem", "Jamun", "Aloe"])
        self.assertNotContains(page, "Active filters")

    def test_a_filtered_or_sorted_list_is_shown_in_full_not_just_the_top_five(self):
        for number in range(5):
            self.species(f"Extra {number}", price=100)
        self.assertEqual(len(self.names(self.get())), 5)
        self.assertEqual(len(self.names(self.get(max_price="900"))), 8)
        sorted_page = self.get(sort="price_asc")
        self.assertEqual(len(self.names(sorted_page)), 8)
        self.assertNotContains(sorted_page, "Showing the top")

    def test_htmx_gets_only_the_shortlist_and_a_tidy_address(self):
        page = self.client.get(self.url, {"purpose": "", "setting": "OUTDOOR", "max_price": "", "sort": "score"},
                               HTTP_HX_REQUEST="true")
        self.assertTemplateUsed(page, "matching/_shortlist.html")
        self.assertTemplateNotUsed(page, "matching/match_results.html")
        self.assertEqual(page["HX-Push-Url"], f"{self.url}?setting=OUTDOOR")

    def test_htmx_clearing_returns_the_full_list_at_the_plain_address(self):
        page = self.client.get(self.url, HTTP_HX_REQUEST="true")
        self.assertEqual(self.names(page), ["Neem", "Jamun", "Aloe"])
        self.assertEqual(page["HX-Push-Url"], self.url)

    def test_filters_cannot_bring_in_an_invasive_plant(self):
        self.species("Mesquite", price=1, is_invasive=True)
        self.assertNotContains(self.get(max_price="900", sort="price_asc"), "Mesquite")

    def test_another_customers_profile_is_still_a_404(self):
        from accounts.models import User

        self.client.force_login(User.objects.create_user("o@example.com", "x", full_name="Oz Ali"))
        self.assertEqual(self.get(sort="price_asc").status_code, 404)

    def test_a_profile_with_no_matches_has_no_filter_controls(self):
        self.profile.region = self.other_region
        self.profile.save()
        self.assertNotContains(self.get(), "bt-filters")
