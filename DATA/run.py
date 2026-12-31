import data_fetch as fetch
import analysis

#load all the data into the database
fetch.store_water_data()
fetch.get_interchange()
fetch.store_price_data()
fetch.get_ail_forecasts() #not used in the probit, but combined_data() needs it to merge

#fit the monthly probits and save the graph
analysis.monthly_threshold()
