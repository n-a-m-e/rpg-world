"""Qualification of native latent population attribution."""
import sqlite3
import unittest

from rpg_world.population import latent_population_attribution


class LatentPopulationAttributionTest(unittest.TestCase):
    def test_all_classifications(self):
        with sqlite3.connect(':memory:') as c:
            c.executescript("""
                create table locations(id integer primary key,parent_location_id);
                create table background_population_sources(id integer primary key,location_id);
                create table latent_entities(id integer primary key,location_id,cohort_id,
                    count_estimate,status,crystallized_entity_id,latent_kind);
                create table background_population_identity_links(partition_id,local_uid,
                    status,actor_id,latent_entity_id);
                create table sched_population_groups(cohort integer primary key);
                insert into sched_population_groups values (7);
                insert into locations values (1,null),(2,1),(3,null),(4,null);
                insert into background_population_sources values (10,1),(20,4),(21,4);
                insert into latent_entities values
                    (1,2,null,1,'latent',null,'person'),
                    (2,2,7,1,'latent',null,'person'),
                    (3,2,7,1,'latent',null,'person'),
                    (4,2,null,3,'partially_crystallized',99,'person'),
                    (5,3,null,1,'latent',null,'person'),
                    (6,2,null,8,'latent',null,'person'),
                    (7,4,null,1,'latent',null,'person'),
                    (8,2,null,1,'crystallized',100,'person'),
                    (9,2,null,1,'latent',null,'object');
                insert into background_population_identity_links values
                    (11,101,'latent',null,1),(11,102,'latent',null,3);
            """)
            before=list(c.iterdump())
            result=latent_population_attribution(c)
            self.assertEqual([(r['latent'],r['classification']) for r in result],[
                (1,'background_linked'),(2,'cohort_linked'),
                (3,'multiple_lineages'),(4,'partial_lineage_unresolved'),
                (5,'geography_unresolved'),(6,'geographic_candidate'),
                (7,'geography_unresolved')])
            self.assertEqual(result[0]['background_links'],((11,101,'latent',None),))
            self.assertEqual(result[5]['source_candidate'],10)
            self.assertIsNone(result[6]['source_candidate'])
            self.assertEqual([r['count'] for r in result],[1,1,1,3,1,8,1])
            self.assertEqual(sum(r['count'] for r in result),16)
            self.assertEqual([r['cohort'] for r in result],[None,7,7,None,None,None,None])
            self.assertEqual(result[2]['background_links'],((11,102,'latent',None),))
            self.assertEqual(result[3]['crystallized_entity'],99)
            self.assertEqual(result[3]['status'],'partially_crystallized')
            self.assertEqual([r['location'] for r in result],[2,2,2,2,3,2,4])
            for _ in range(3):
                self.assertEqual(latent_population_attribution(c),result)
                self.assertEqual(list(c.iterdump()),before)
            self.assertEqual(list(c.iterdump()),before)

    def test_social_cohort_is_not_execution_ownership(self):
        with sqlite3.connect(':memory:') as c:
            c.executescript("""
                create table locations(id integer primary key,parent_location_id);
                create table background_population_sources(id integer primary key,location_id);
                create table latent_entities(id integer primary key,location_id,cohort_id,
                    count_estimate,status,crystallized_entity_id,latent_kind);
                create table background_population_identity_links(partition_id,local_uid,
                    status,actor_id,latent_entity_id);
                create table sched_population_groups(cohort integer primary key);
                insert into locations values (1,null);
                insert into background_population_sources values (10,1);
                insert into latent_entities values
                    (1,1,8,1,'latent',null,'person'),
                    (2,1,8,1,'latent',null,'person');
                insert into background_population_identity_links values (11,101,'latent',null,2);
            """)
            before=list(c.iterdump())
            result=latent_population_attribution(c)
            self.assertEqual([r['classification'] for r in result],
                ['geographic_candidate','background_linked'])
            self.assertEqual([r['cohort'] for r in result],[8,8])
            self.assertEqual([r['execution_cohort'] for r in result],[False,False])
            self.assertEqual(list(c.iterdump()),before)
